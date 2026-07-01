# PyShowwwcase implementations

This document describes the three reference implementations that ship in
`implementations/`, what each backend pipeline does, and the **porting decisions**
that make each one differ from the generic [template](howto.md). For the overall
architecture see [README.md](README.md); to build your own, see
[howto.md](howto.md).

All three share the identical generic base (auth, file manager, queue, base
views). They differ only in the `# CUSTOM CODE` block of `views.py`, the
`run.html` / `show.html` templates, the custom `settings.py` values, and the
`setup/` wiring. The table below summarizes the per-pipeline knobs:

| Setting | pipex | proticelli | hpaseg |
|---|---|---|---|
| `ARGS_FILE` | `pipex_batch_list.txt` | `run_settings.json` | `batch.csv` |
| `SHOW_DIRECTORY` | `show` | `output` | `show` |
| `REDIRECT_BASE_URL` | `/pyshowwwcase/pipex` | `/pyshowwwcase/proticelli` | `/pyshowwwcase/hpaseg` |
| Show strategy | self-hosted `show.html` (+ TissUUmaps web export) | redirect to external EllViewer | generate EllViewer CSV, redirect |
| Custom views | `serve_image`, `show_project`, `convert_image`, `convert_markers`, `start_run` | `serve_image`, `viewer`, `show_project`, `start_run` | `show_project`, `viewer`, `scale_image`, `convert_image`, `start_run` |

The three illustrate the **three ways to do "show"**, which is the main axis
along which integrations differ.

---

## pipex — the rich, self-hosted results page

**Pipeline.** PIPEX is a multi-step bio-image analysis pipeline (segmentation +
downstream clustering/correlation). It produces a large set of result images
(correlation heatmaps/dendrograms, marker boxplots, Leiden/K-means clustering
plots, segmentation overlays) and, optionally, a **TissUUmaps web export**
(an interactive viewer exported as a static `index.html` bundle).

**Run.** The run form builds a PIPEX **batch command line**. `start_run`
substitutes a `###dir###` placeholder with the project's run directory and
requires a `-data=###dir### ` token to be present (a sanity guard that the form
produced a real PIPEX command). `ARGS_FILE` is `pipex_batch_list.txt`.

**Show — the elaborate case.** `show_project` is the largest of the three. On
first view it walks the project output, converts each result into a
display-sized image, and renders `show.html` with whichever of the ~12 known
result types exist. Two pipeline-specific helpers support this:

- `convert_image` — thumbnails a regular result image to `SHOW_IMAGE_SIZE`.
- `convert_markers` — normalizes a raw marker channel (per-channel min/max) into
  a viewable RGBA PNG.

**Porting decisions specific to pipex:**

- **TissUUmaps web export passthrough.** If the pipeline produced a
  `TissUUmaps_webexport/index.html`, `show_project` flags the template to embed
  that interactive viewer instead of the static image grid. `serve_image` has a
  special branch: a `web/...` path is served from the export folder (via
  `safe_path`), everything else from `SHOW_DIRECTORY`.
- **`<base href>` injection on `index.html`.** When the file browser serves the
  export's `index.html` (through `goto_file`), a `<base href>` pointing at the
  export's media URL is injected **into the response only** — the file on disk is
  never mutated — so the export's relative asset links resolve correctly.
- **`convert_markers` guards a constant image** (all-equal pixels) to avoid a
  `0/0 → NaN` when normalizing.

pipex is the implementation to copy when your pipeline produces **many result
images you want to present together on one page**, possibly with an embedded
interactive export.

---

## proticelli — redirect to the external EllViewer

**Pipeline.** A protein-visualization pipeline. Its result is a set of layered
channel images meant to be explored interactively, so there is **no local
results page at all** — show hands off to EllViewer (Emma Lundberg lab's
serverless image viewer hosted at `lundberglab.stanford.edu/ellviewer`).

**Run.** The run form collects 8 fields (cell line, gene, mode, four image
channels, etc.). The key decision here is that `start_run` builds the run config
as **real JSON via `json.dumps`** (not string concatenation) so that
user-supplied values can't break or inject into the config, and it guards that
all 8 fields are present. `ARGS_FILE` is `run_settings.json`.

**Show — the minimal case.** `show_project` does almost nothing: it records the
project name in the session and **redirects the browser to a static
`ellviewer.html?csv=<viewer URL>`**. A small `viewer(request, filename)` view
serves the pre-existing `show.csv` and the images from the project's
`SHOW_DIRECTORY` (which here is **`output`** — see below). `home.html` opens show
with `window.open` so the viewer launches in a new tab.

**Porting decisions specific to proticelli:**

- **`SHOW_DIRECTORY = 'output'` (the outlier).** Unlike the others, proticelli's
  pipeline writes directly into the directory the web app serves from, so no
  separate display-conversion step is needed. The CSV (`show.csv`) is static.
- **`viewer` view was hardened.** The original `viewer` route was an
  unauthenticated path-traversal vector; it now requires a session, validates the
  project name, and resolves files through `safe_path`.
- **No image-processing dependencies are actually used** by the view code (the
  `convert_*` helpers were removed), even though the requirements still list the
  scientific stack.

proticelli is the implementation to copy when your pipeline's results are best shown
in **an external/standalone viewer** and PyShowwwcase only needs to serve files
and redirect.

---

## hpaseg — generate an EllViewer CSV, then redirect

**Pipeline.** HPAseg is a batch segmentation + single-cell quantification tool
for HPA-style brightfield IHC images (hematoxylin/DAB). For each image it
deconvolves the stains, segments nuclei into cells, quantifies per-cell
intensity, classifies cells positive/negative at two thresholds, and writes a set
of overlay images plus `cell_data.csv`.

**Run.** The run form produces the pipeline's **6-column `batch.csv`**
(`image_uri,type,distribution,output_folder,output_prefix,parameters`). `ARGS_FILE`
is `batch.csv`. Two placeholders are substituted in `start_run`:

- `###dir###` → the project's `output_folder` (where results land).
- `###img###` → the in-container run path **for an uploaded file**, or stripped to
  empty **for an external `http…` URL** (so the pipeline reads the URL directly).

The `output_prefix` (the protein name) is sanitized client-side
(`replace(/[^\w-]/g, '_')`) because the pipeline turns it into a filename on disk.

**Show — the "build the CSV yourself" case (a hybrid of proticelli + pipex).**
hpaseg sits between the other two: like pipex it **converts the pipeline outputs
into display layers**, but like proticelli it **shows them in EllViewer**. On first
view `show_project`:

1. converts each pipeline output (the source image, nuclei/protein channels, the
   low/high protein masks, the segmentation overlay, the nuclei-blob seeds, and
   the binarized positive-cell overlays) into display-sized PNGs — the source
   image is saved as PNG specifically because EllViewer/browsers can't render
   TIFF;
2. **generates an EllViewer `metadata.csv`** (`uri,name,clip,transparency,color,
   default`) listing whichever layers exist, with the masks set
   `transparency=1.0` and hex-tinted so they overlay the base image;
3. redirects to `ellviewer.html?csv=<metadata URL>`.

A `viewer` view (same shape as proticelli's) serves the generated CSV and PNGs;
`home.html` opens show in a new tab. `scale_image` thumbnails a layer;
`convert_image` normalizes a single-channel image to a tinted RGBA layer.

**Porting decisions specific to hpaseg:**

- **Was migrated from a stacked-canvas `show.html` to EllViewer** (the old page
  layered `<img>`/canvas elements; EllViewer is a much better multi-channel
  experience). `show.html` remains in the tree but is unreachable, like proticelli's.
- **Tracks the upstream pipeline's batch format.** When the HPAseg pipeline
  changed `batch.csv` from a 9-column to the current 6-column layout, the run
  form and `start_run` were updated to match — this is the kind of coupling to
  watch when the backend evolves.
- **Surfaces the newer pipeline layers** (`nuclei_blobs`, binarized positive-cell
  overlays) as additional EllViewer channels.

hpaseg is the implementation to copy when you want EllViewer's viewer **but** your
pipeline's raw outputs need a conversion/normalization pass and a generated
channel manifest first.

---

## Choosing a starting point for a new integration

| If your pipeline… | Start from |
|---|---|
| produces many result images to present on one page (± an interactive export) | **pipex** |
| produces files best explored in an external/standalone viewer, ready as-is | **proticelli** |
| needs its outputs converted/normalized, then shown in EllViewer | **hpaseg** |
| is none of the above / you want the cleanest base | **template** (see [howto.md](howto.md)) |
