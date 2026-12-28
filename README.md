# Sujit Silas Armstrong

This repository contains the source for [my research portfolio](https://sujitsilas.github.io/). The [text profile](llms.txt) links to my CV, researcher profiles and selected papers.

## Updating the profile

- Edit the visible biography and papers in [index.html](index.html). Keep the JSON-LD profile and [text version](llms.txt) consistent with the page. Preserve the existing Google Analytics tag.
- Use the same researcher ID across the profile and publication records. Check author order against the journal or preprint and distinguish preprints from journal articles.
- Use [the website CV](assets/Sujit_Complete_CV.pdf) for both public CV addresses. Keep personal contact details and editable application files outside this repository.
- Refresh the relevant dates in [sitemap.xml](sitemap.xml) when the profile or CV changes significantly.

## Checking a change

Run the offline tests from the repository root with Python 3.

```sh
python3 -B -m unittest discover -s .github/scripts
```

The [Pages workflow](.github/workflows/pages.yml) publishes selected files and inserts the annual mileage total during the build. The tests use synthetic activities and run without a Garmin connection.
