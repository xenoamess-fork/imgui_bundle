from __future__ import annotations

from imgui_bundle import (
    imgui,
)
from imgui_bundle.immapp import static


@static()
def demo_gui():
    # imgui.new_frame()
    imgui.begin("hello world test")
    statics = demo_gui
    if not hasattr(statics, "text"):
        statics.text = "Hello, world!"
    _, statics.text = imgui.input_text("Input text", statics.text)
    imgui.end()
    # imgui.render()


def main():
    from imgui_bundle import immapp

    immapp.run(
        demo_gui,
        window_size=(800, 600),
    )


if __name__ == "__main__":
    main()
