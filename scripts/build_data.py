"""Build index.html (and data_build/dashboard_data.json) from the census workbooks and boundaries.

Run from the project root:  python scripts/build_data.py
Needs: pandas, openpyxl, xlrd, shapely
"""
import json, re
from pathlib import Path
import pandas as pd
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely import set_precision

ROOT = Path(__file__).resolve().parent.parent
PROVINCES = {'PUNJAB': 'Punjab', 'SINDH': 'Sindh', 'BALOCHISTAN': 'Balochistan',
             'KHYBER PAKHTUNKHWA': 'Khyber Pakhtunkhwa',
             'ISLAMABAD CAPITAL TERRITORY': 'Islamabad'}
SIZE_UNDER_5 = ('UNDER 1.0', '1.0 TO UNDER 2.5', '2.5 TO UNDER 5.0')


def read_table(path, name_col=0):
    """Return ({unit: values}, {unit: {size_band: values}}), units in file order."""
    frame = pd.read_excel(path, 0, header=None)
    totals, bands, unit = {}, {}, None
    for _, row in frame.iterrows():
        label = row.iloc[name_col]
        if not isinstance(label, str) or not label.strip():
            continue
        label = label.strip()
        values = [float(x) for x in row.iloc[name_col + 1:]
                  if isinstance(x, (int, float)) and not pd.isna(x)]
        if label in PROVINCES or label.endswith((' DIVISION', ' DISTRICT', ' AREA', ' TERRITORY')):
            unit = label
            if any(values):                      # one-row-per-unit tables
                totals.setdefault(unit, values)
        elif unit and label == 'PRIVATE-FARMS TOTAL':
            totals[unit] = values
        elif unit and label in SIZE_UNDER_5:
            bands.setdefault(unit, {})[label] = values
    return totals, bands


def read_horsepower(path):
    """Machinery table 2: one block per unit, one row per tractor make.
    Returns {unit: [all, below 45, 45-55, 56-65, 66-99, 100 and above]} summed over makes."""
    frame = pd.read_excel(path, 0, header=None)
    out, unit = {}, None
    for _, row in frame.iterrows():
        label = row.iloc[0]
        if not isinstance(label, str) or not label.strip():
            continue
        label = label.strip()
        if label in PROVINCES or label.endswith((' DIVISION', ' DISTRICT', ' AREA', ' TERRITORY')):
            unit = label
        elif unit:
            values = pd.to_numeric(row.iloc[1:7], errors='coerce').fillna(0).tolist()
            if any(values):
                prev = out.get(unit, [0] * 6)
                out[unit] = [a + b for a, b in zip(prev, values)]
    return out


def hierarchy(units):
    """Assign every unit a level, province and division from the file order."""
    out, province, division = [], None, None
    for u in units:
        if u in PROVINCES:
            province, division = PROVINCES[u], None
            out.append((u, 'province', province, None))
        elif u.endswith(' DIVISION') or u == 'FEDERAL CAPITAL AREA':
            division = 'Federal Capital' if u == 'FEDERAL CAPITAL AREA' else title(u[:-9])
            out.append((u, 'division', province, division))
        else:
            out.append((u, 'district', province, division))
    return out


def title(s):
    return ' '.join(w.capitalize() for w in s.split())


def short_name(u):
    if u in PROVINCES:
        return PROVINCES[u]
    if u == 'FEDERAL CAPITAL AREA':
        return 'Federal Capital'
    return title(re.sub(r' (DISTRICT|DIVISION)$', '', u))


# ---------------------------------------------------------------- indicators
def div(a, b, k=1.0):
    return None if a is None or not b else a / b * k


def metrics(u, T, B):
    def v(t, i):
        row = T[t].get(u)
        return None if row is None or i >= len(row) else row[i]

    def total(t, idx):
        vals = [v(t, i) for i in idx]
        return None if any(x is None for x in vals) else sum(vals)

    farms = v('t1', 0)
    under5 = sum(B['t1'][u][k][0] for k in SIZE_UNDER_5 if k in B['t1'].get(u, {}))
    cult = v('t3', 4)
    irrigated, unirrigated = v('t4', 1), v('t4', 10)
    net = None if irrigated is None else irrigated + unirrigated
    cropped = v('t5', 0)
    tubewells, tw_solar = v('m3', 1), v('m3', 3)
    tractors = v('m1', 0)
    hp_all, hp_high = v('m2', 0), total('m2', (3, 4, 5))
    households = v('t2', 2)
    livestock = total('t6', range(9))
    return {
        'households': households,
        'female_head_share': div(v('t2', 1), households, 100),
        'farms': farms,
        'farm_area': v('t3', 2),
        'avg_farm': div(v('t3', 2), farms),
        'small_share': div(under5, farms, 100),
        'owner_share': div(v('t1', 1), farms, 100),
        'tenant_share': div(v('t1', 3), farms, 100),
        'cultivated': cult,
        'cult_share': div(cult, v('t3', 2), 100),
        'cropped': cropped,
        'intensity': div(cropped, cult, 100),
        'irrig_area': irrigated,
        'irrig_share': div(irrigated, net, 100),
        'tubewells': tubewells,
        'tubewell_density': div(tubewells, cult, 1000) if (cult or 0) >= 1000 else None,
        # a share of a handful of tube wells is not comparable
        'solar_share': div(tw_solar, tubewells, 100) if (tubewells or 0) >= 100 else None,
        'tractors': tractors,
        'tractor_density': div(tractors, cult, 1000) if (cult or 0) >= 1000 else None,
        'fodder_area': v('t9', 0),
        'wheat': v('t5', 1), 'rice': v('t5', 2), 'maize': v('t5', 3), 'cotton': v('t5', 4),
        'sugarcane': v('t5', 5), 'fodder': v('t5', 6),
        'hp_share': div(hp_high, hp_all, 100) if (hp_all or 0) >= 100 else None,
        'livestock': livestock,
        'cattle': v('t6', 0), 'buffalo': v('t6', 1), 'sheep': v('t6', 2), 'goats': v('t6', 3),
        'camels': v('t6', 4),
    }


# (key, label, theme, unit, decimals, kind, higher_is_better or None, definition)
INDICATORS = [
    ('households', 'Agricultural households', 'Households', 'households', 0, 'count', None, 'Households that separately cultivate land or rear livestock.'),
    ('female_head_share', 'Female-headed households', 'Households', '%', 1, 'ratio', None, 'Agricultural households headed by a woman, as a share of all agricultural households.'),
    ('farms', 'Number of farms', 'Farms & Land', 'farms', 0, 'count', None, 'Private farms.'),
    ('farm_area', 'Farm area', 'Farms & Land', 'acres', 0, 'count', True, 'Total area of private farms.'),
    ('avg_farm', 'Average farm size', 'Farms & Land', 'acres', 1, 'ratio', True, 'Farm area divided by number of farms.'),
    ('small_share', 'Farms under 5 acres', 'Farms & Land', '%', 1, 'ratio', None, 'Share of farms smaller than 5 acres.'),
    ('owner_share', 'Owner-operated farms', 'Farms & Land', '%', 1, 'ratio', None, 'Farms run by their owner, as a share of all farms.'),
    ('tenant_share', 'Tenant-operated farms', 'Farms & Land', '%', 1, 'ratio', None, 'Farms run by tenants, as a share of all farms.'),
    ('cultivated', 'Cultivated area', 'Farms & Land', 'acres', 0, 'count', True, 'Cultivated area on private farms.'),
    ('cult_share', 'Cultivated share of farm area', 'Farms & Land', '%', 1, 'ratio', True, 'Cultivated area as a share of farm area.'),
    ('cropped', 'Total cropped area', 'Crops', 'acres', 0, 'count', True, 'Area under crops over the year, counting each crop sown.'),
    ('intensity', 'Cropping intensity', 'Crops', '%', 1, 'ratio', True, 'Total cropped area as a percentage of cultivated area.'),
    ('fodder_area', 'Fodder area', 'Crops', 'acres', 0, 'count', True, 'Area under fodder on private farms.'),
    ('wheat', 'Wheat share', 'Crops', '%', 1, 'ratio', None, 'Wheat as a share of total cropped area.'),
    ('rice', 'Rice share', 'Crops', '%', 1, 'ratio', None, 'Rice as a share of total cropped area.'),
    ('maize', 'Maize share', 'Crops', '%', 1, 'ratio', None, 'Maize as a share of total cropped area.'),
    ('cotton', 'Cotton share', 'Crops', '%', 1, 'ratio', None, 'Cotton as a share of total cropped area.'),
    ('sugarcane', 'Sugarcane share', 'Crops', '%', 1, 'ratio', None, 'Sugarcane as a share of total cropped area.'),
    ('fodder', 'Fodder share', 'Crops', '%', 1, 'ratio', None, 'Fodder as a share of total cropped area.'),
    ('irrig_area', 'Irrigated area', 'Water & Machinery', 'acres', 0, 'count', True, 'Irrigated area on private farms.'),
    ('irrig_share', 'Irrigated share', 'Water & Machinery', '%', 1, 'ratio', True, 'Irrigated area as a share of irrigated plus un-irrigated area.'),
    ('tubewells', 'Tube wells', 'Water & Machinery', 'units', 0, 'count', True, 'Number of tube wells (lift pumps not included).'),
    ('tubewell_density', 'Tube wells per 1,000 cultivated acres', 'Water & Machinery', 'per 1,000 ac', 1, 'ratio', True, 'Tube wells for every 1,000 cultivated acres. Left blank below 1,000 cultivated acres.'),
    ('solar_share', 'Solar-powered tube wells', 'Water & Machinery', '%', 1, 'ratio', True, 'Solar tube wells as a share of all tube wells. Left blank where there are fewer than 100 tube wells.'),
    ('tractors', 'Tractors', 'Water & Machinery', 'units', 0, 'count', True, 'Number of tractors.'),
    ('tractor_density', 'Tractors per 1,000 cultivated acres', 'Water & Machinery', 'per 1,000 ac', 1, 'ratio', True, 'Tractors for every 1,000 cultivated acres. Left blank below 1,000 cultivated acres.'),
    ('hp_share', 'Tractors above 55 horsepower', 'Water & Machinery', '%', 1, 'ratio', None, 'Tractors of 56 horsepower or more, as a share of all tractors. Left blank below 100 tractors.'),
    ('livestock', 'Total livestock', 'Livestock', 'head', 0, 'count', True, 'Cattle, buffalo, sheep, goats, camels, horses, mules, asses and yaks.'),
    ('cattle', 'Cattle', 'Livestock', 'head', 0, 'count', True, 'Number of cattle.'),
    ('buffalo', 'Buffalo', 'Livestock', 'head', 0, 'count', True, 'Number of buffalo.'),
    ('sheep', 'Sheep', 'Livestock', 'head', 0, 'count', True, 'Number of sheep.'),
    ('goats', 'Goats', 'Livestock', 'head', 0, 'count', True, 'Number of goats.'),
    ('camels', 'Camels', 'Livestock', 'head', 0, 'count', True, 'Number of camels.'),
]

# boundary name -> census district (spelling differences and newer districts)
ALIAS = {
    'D. I. Khan': 'Dera Ismail Khan', 'South Waziristan Lower': 'South Waziristan',
    'South Waziristan Upper': 'South Waziristan', 'Kohistan Lower': 'Lower Kohistan',
    'Kohistan Upper': 'Upper Kohistan', 'Chitral Lower': 'Lower Chitral',
    'Chitral Upper': 'Upper Chitral', 'Dir Lower': 'Lower Dir', 'Dir Upper': 'Upper Dir',
    'Central Karachi': 'Karachi Central', 'East Karachi': 'Karachi East',
    'Korangi Karachi': 'Korangi', 'Malir Karachi': 'Malir', 'South Karachi': 'Karachi South',
    'West Karachi': 'Karachi West', 'Malakand': 'Malakand Protected Area',
    'Murree': 'Rawalpindi', 'Hub': 'Lasbela', 'Usta Mohammad': 'Jaffarabad',
}
MERGED_NOTES = {'Rawalpindi': 'Map includes Murree.', 'Lasbela': 'Map includes Hub.',
                'Jaffarabad': 'Map includes Usta Mohammad.',
                'South Waziristan': 'Map combines Upper and Lower.',
                'Keamari': 'No boundary in the map file, so it is not drawn. Very small farm base.',
                'Karachi West': 'Map polygon also covers Keamari. Very small farm base.'}
NO_DATA_PROVINCES = {'Azad Kashmir', 'Gilgit Baltistan', 'Jammu and Kashmir', 'Siachen Glacier'}


def rings(geom):
    polys = geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]
    out = []
    for p in polys:
        if p.area < 0.0008:          # drop tiny islands
            continue
        for ring in [p.exterior, *p.interiors]:
            out.append([[round(x, 3), round(y, 3)] for x, y in ring.coords])
    return out or [[[round(x, 3), round(y, 3)] for x, y in max(polys, key=lambda p: p.area).exterior.coords]]


def simplify(g, tol=0.012):
    s = g.simplify(tol, preserve_topology=True)
    return g if s.is_empty else s


def build_map(district_names):
    norm = lambda s: re.sub('[^A-Z]', '', s.upper())
    lookup = {norm(n): n for n in district_names}
    gj = json.loads((ROOT / 'Boundaries/pak_admin3.geojson').read_text(encoding='utf-8'))
    groups, missing = {}, []
    for f in gj['features']:
        p = f['properties']
        name = ALIAS.get(p['adm3_name'], p['adm3_name'])
        if p['adm1_name'] in NO_DATA_PROVINCES:
            key = ('nodata', p['adm1_name'])
        else:
            found = lookup.get(norm(name))
            if not found:
                missing.append(p['adm3_name'])
                continue
            key = ('district', found)
        groups.setdefault(key, []).append(shape(f['geometry']).buffer(0))
    if missing:
        raise SystemExit(f'Boundary districts with no census match: {missing}')
    features = [{'name': k[1], 'data': k[0] == 'district', 'rings': rings(simplify(unary_union(g)))}
                for k, g in groups.items()]
    prov = json.loads((ROOT / 'Boundaries/pak_admin1.geojson').read_text(encoding='utf-8'))
    outlines = [{'name': f['properties']['adm1_name'],
                 'rings': rings(simplify(shape(f['geometry']).buffer(0), 0.02))}
                for f in prov['features']]
    return features, outlines


def main():
    files = {'t1': ('Table_1_District.xls', 0), 't2': ('Table_2_District.xls', 0),
             't9': ('Table_9_District.xls', 0), 't3': ('Table_3_District.xls', 0),
             't4': ('Table_4_District.xls', 0), 't5': ('Table_5_District.xls', 0),
             't6': ('Table_6_District.xls', 0), 'm1': ('p3_prv_tbl_01.xlsx', 1),
             'm3': ('p3_prv_tbl_3.xlsx', 0)}
    T, B = {}, {}
    for key, (name, col) in files.items():
        T[key], B[key] = read_table(ROOT / 'Data' / name, col)
    T['m2'] = read_horsepower(ROOT / 'Data' / 'p3_prv_tbl_02.xlsx')
    # Islamabad appears as territory / capital area / district; some sheets omit a level
    for key in T:
        src = next((T[key][n] for n in ('ISLAMABAD DISTRICT', 'ISLAMABAD CAPITAL TERRITORY') if n in T[key]), None)
        for n in ('ISLAMABAD DISTRICT', 'FEDERAL CAPITAL AREA', 'ISLAMABAD CAPITAL TERRITORY'):
            if src is not None:
                T[key].setdefault(n, src)

    units = []
    for u, level, province, division in hierarchy(list(T['t3'])):
        entry = {'name': short_name(u), 'level': level, 'province': province, 'division': division,
                 'values': {k: (None if x is None else round(x, 3)) for k, x in metrics(u, T, B).items()}}
        if u == 'CHOLISTAN AREA':
            entry.update(level='area', name='Cholistan Area')
        if level == 'district' and entry['name'] in MERGED_NOTES:
            entry['note'] = MERGED_NOTES[entry['name']]
        units.append(entry)

    features, outlines = build_map([x['name'] for x in units if x['level'] == 'district'])
    meta = [dict(zip(('key', 'label', 'theme', 'unit', 'dec', 'kind', 'better', 'about'), i))
            for i in INDICATORS]
    data = {'indicators': meta, 'units': units, 'map': features, 'outlines': outlines}
    template = (ROOT / 'src' / 'template.html').read_text(encoding='utf-8')
    payload = json.dumps(data, separators=(',', ':')).replace('</', '<\\/')
    (ROOT / 'index.html').write_text(template.replace('/*__DATA__*/null', payload), encoding='utf-8')

    out = ROOT / 'data_build' / 'dashboard_data.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')

    # ---- consistency checks ----
    from collections import Counter
    print(Counter(x['level'] for x in units))
    drawn = {f['name'] for f in features if f['data']}
    print('districts without a polygon:', [x['name'] for x in units if x['level'] == 'district' and x['name'] not in drawn])
    nulls = Counter(k for x in units if x['level'] == 'district' for k, v in x['values'].items() if v is None)
    print('missing values by indicator:', dict(nulls))
    for key in ('farms', 'cultivated', 'cropped', 'irrig_area', 'tubewells', 'tractors', 'livestock'):
        for p in PROVINCES.values():
            tot = next(x for x in units if x['level'] == 'province' and x['name'] == p)['values'][key]
            parts = sum(x['values'][key] or 0 for x in units
                        if x['level'] in ('district', 'area') and x['province'] == p)
            if tot and abs(parts - tot) / tot > 0.005:
                print(f'  MISMATCH {key} {p}: districts {parts:,.0f} vs province {tot:,.0f}')
    # cross-table checks
    for x in units:
        v = x['values']
        if v['fodder_area'] is not None and v['cropped'] and v['fodder'] is not None:
            if abs(v['fodder_area'] / v['cropped'] * 100 - v['fodder']) > 0.2:
                print(f"  FODDER MISMATCH {x['name']} ({x['level']})")
    for u in T['m1']:
        if u in T['m2'] and abs(T['m2'][u][0] - T['m1'][u][0]) > max(1, 0.005 * T['m1'][u][0]):
            print(f"  TRACTOR MISMATCH {u}: {T['m2'][u][0]:,.0f} vs {T['m1'][u][0]:,.0f}")
    for u, row in T['t2'].items():
        if len(row) != 3 or abs(row[0] + row[1] - row[2]) > 2:
            print(f'  HOUSEHOLD ROW MISMATCH {u}: {row}')
    print('wrote', out, f'{out.stat().st_size/1024:.0f} KB')


if __name__ == '__main__':
    main()
