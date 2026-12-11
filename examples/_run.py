"""
Shared by the examples: `run(app)` is `app.run()` plus two options for smoke tests,

    python -m examples.showcase --frames 30 --screenshot shot.png

which render that many frames, save the last one and quit.
"""
import argparse

import appshell


def run(app: appshell.Application) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, default=None, help="quit after this many frames")
    parser.add_argument("--screenshot", default=None, help="save the last frame to this image file")
    args = parser.parse_args()
    frames = args.frames if args.frames is not None else (30 if args.screenshot else None)

    if args.screenshot:
        class Shooter(appshell.Layer):
            def on_update(self, dt):
                if self.app.frame == frames:
                    self.app.screenshot(args.screenshot)      # saves the frame being made

        app.push_overlay(Shooter)
    app.run(max_frames=frames)
