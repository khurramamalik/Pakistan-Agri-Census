# Pakistan Agriculture Atlas

A single-page dashboard of district, division and province indicators from Pakistan's [7th Agricultural Census (2024–25)](https://www.pbs.gov.pk/agriculture-census/): households, farms and land, crops, water and machinery, and livestock.

The whole dashboard is one file, [`index.html`](index.html). Data and map shapes are built into it, so it opens offline by double-clicking and needs no server, libraries or API keys.

## What is in it

| Tab | What you get |
| --- | --- |
| **District map** | A district choropleth for each of 33 indicators, with the top 15 and bottom 15 districts beside it. Click a district for its value and rank, then open its profile. |
| **Province** | Pick a province: headline figures, a "where it stands" chart, a bar chart per indicator and a summary table. |
| **Division** | The same for any division. |
| **District** | The same for any district. |

Each profile compares the selection with:

- the district just above and just below it in the national ranking,
- the leading district in the same province,
- the leading district in Pakistan.

The summary table can be downloaded as CSV. Every view has its own link (for example `index.html#tab=district&province=Punjab&division=Faisalabad&district=Jhang`).

## Publish on GitHub Pages

1. Create a repository and push this folder to it.
2. In the repository, open **Settings → Pages**.
3. Under **Build and deployment**, choose **Deploy from a branch**, pick `main` and `/ (root)`, and save.
4. The dashboard appears at `https://<username>.github.io/<repository>/` after a minute or two.

Only `index.html` is needed to run the site. The other folders are there so the page can be rebuilt. The boundary files are about 45 MB; leave them out if you only want the page.

## Rebuild from the source files

```
pip install -r requirements.txt
python scripts/build_data.py
```

This reads `Data/` and `Boundaries/`, writes `data_build/dashboard_data.json`, and generates `index.html` from `src/template.html`. Edit the template, not `index.html`.

```
Data/                 census workbooks (district tables and machinery tables)
Boundaries/           administrative boundaries (GeoJSON)
src/template.html     page layout, styles and scripts
scripts/build_data.py data extraction, indicator definitions, map simplification
data_build/           the extracted data as JSON
index.html            the finished dashboard
```

## How to read the figures

- All figures cover **private farms**, except livestock, machinery and tube wells, which are district totals as tabulated.
- **Female-headed households** comes from the table on the gender of the head of agricultural households.
- **Irrigated share** is irrigated area divided by irrigated plus un-irrigated area.
- **Cropping intensity** is total cropped area as a percentage of cultivated area.
- **"Best" means the highest value.** For shares such as tenancy, small farms or a single crop, highest is not necessarily good, and the map view says "Highest".
- **Province and division pages** compare counts and areas as an average per district, so that a province total is not compared with a single district.
- Census counts are estimates and can be fractional in the source; they are shown rounded.
- A share or density is left blank when its base is too small to compare: fewer than 100 tube wells (solar share), fewer than 100 tractors (horsepower share) or fewer than 1,000 cultivated acres (densities).
- "Not reported" means the district does not appear in that table.

## Coverage and known gaps

- 136 districts, 31 divisions, and Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan and Islamabad.
- Azad Jammu and Kashmir and Gilgit-Baltistan are not in these tables and are hatched on the map.
- Keamari has no polygon in the boundary file; it is listed and ranked but not drawn (the West Karachi shape covers it).
- Murree, Hub and Usta Mohammad are merged into Rawalpindi, Lasbela and Jaffarabad. Upper and Lower South Waziristan are combined.
- The Cholistan area is part of the Punjab and Bahawalpur totals but is not ranked as a district.
- The district workbooks for Tables 1, 2, 3, 4, 6 and 9 have no column headings, and neither do the matching PDFs that were checked. Table titles come from the PBS download list. Their columns were identified from the arithmetic (parts adding to totals) and, for livestock, from the national totals. Check them against the published report before citing.
- **Check before citing:** the source shows 756,169 farms in Khyber district and 445,183 in Peshawar on comparatively small farm areas, and 6.9 million agricultural households in Khyber Pakhtunkhwa. These look implausibly high and are reproduced as given.

## Sources

- [Pakistan Bureau of Statistics, 7th Agricultural Census (2024–25)](https://www.pbs.gov.pk/agriculture-census/): district tables 1, 2, 3, 4, 5, 6 and 9, and the machinery tables on tractor ownership, tractor make and horsepower, and tube wells and lift pumps.
- Administrative boundaries: the files in `Boundaries/`. Their field names follow the UN OCHA common operational datasets; confirm the source and licence before redistributing.

Boundaries are for illustration and imply no official position on any territory.
