# Run Every Road

I'm trying to run every street and path in Boston. It's a pretty big city-sized checklist, so I made this project to turn my Strava runs into a map and keep track of what I've covered.

## My Boston Progress

**[Open my interactive progress map](https://clairematheny2002.github.io/runEveryRoad/progress.html)**

I'm setting up GitHub Pages for the map, so this link may show a 404 until I publish the first report.

Once it's live, you can pan and zoom around Boston, toggle highway types in the layer control, and hover over a segment I've run to see its street name, category, and length. To keep the page quick to open, the map shows my covered streets only; it doesn't draw every unrun street.

- Green lines show streets I've run.

The map is a snapshot, not a live Strava feed. I'll refresh it when I update and republish my progress. The street lines are included in the page; the OpenStreetMap background needs an internet connection.

## How I Count Streets

I compare my GPS tracks with Boston's OpenStreetMap street network. GPS can wander a little, so a street segment counts when enough of it falls within 5 meters of my recorded path. Tiny segments around intersections get a more forgiving overlap threshold.

The code is split into small Python packages for building the street graph, importing my activities, matching runs to streets, and making the report. My raw Strava export, local graph cache, and progress database stay on my computer; the generated map is the one data artifact I deliberately publish.

For the behind-the-scenes data flow, see the [architecture guide](ARCHITECTURE.md).

## A Note on Privacy and Map Data

The map shows the streets I've run, so it can reveal places and routines. I review it before publishing. The map uses OpenStreetMap data and background tiles, with attribution shown on the map. Background tiles load as you view the page and follow the [OpenStreetMap tile usage policy](https://operations.osmfoundation.org/policies/tiles/); I don't bulk-download them.

## How I Publish an Update

Steps for updating the public map:

1. Generate the report. By default, this writes the public-ready file directly to `docs/progress.html`:

   ```sh
   street-runner report
   ```

   You can still choose another output path with `--output`.

2. Review `docs/progress.html` and make sure I'm comfortable sharing the locations it shows.
3. Commit and push `docs/progress.html`. This generated HTML is intentionally public; I keep the rest of `data/` out of Git because it contains my local graph, database, and Strava export.
4. In the repository on GitHub, open **Settings → Pages**, choose **Deploy from a branch**, and select my branch and the `/docs` folder.
5. Once Pages deploys, the map link near the top of this README will open `docs/progress.html`. After future runs, I repeat steps 1–3 to publish an updated snapshot.