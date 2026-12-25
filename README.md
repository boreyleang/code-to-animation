# Code to Animation

Python code types itself, runs, and turns into the animation.

<img src="code-reel-maker/docs/preview.jpg" width="300" alt="Christmas tree made of code characters">

## Folders

- `code-reel-maker/`: the tool that makes the videos
- `christmas-tree/` and other names: one folder per animation, with its code (`code.py`) and settings (`reel.json`)

## Run it

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) and [ffmpeg](https://ffmpeg.org/download.html). You don't need to install Python packages yourself: uv reads them from the script and installs the exact versions in `render_reel.py.lock`.

```
uv run code-reel-maker/scripts/render_reel.py christmas-tree
```

The video is saved inside that folder. Videos are not stored in this repository. To make your own, see [the guide](code-reel-maker/references/guide.md).
