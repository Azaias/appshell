# Upgrading appshell from 0.2.x to 0.3.0

Version 0.3.0 changes public imports. The old paths have been removed. The application
loop, layer hooks, callbacks and file formats are unchanged. You can keep your settings,
window placement and panel layouts.

If you only import `Application`, `ApplicationSpec` and `Layer` from `appshell`, those
imports still work. So do `appshell.__version__`, `appshell.log` and the blocking file
dialogs in `appshell.filedialog`.

## Events and input

For example, this 0.2.x handler uses three names that moved.

```python
import appshell

class Editor(appshell.Layer):
    @appshell.on(appshell.KeyPressEvent)
    def key(self, event):
        if event.key == appshell.Key.ESCAPE:
            self.app.request_close()
            return True
```

In 0.3.0, import the event class and decorator from `core.event` and the key code from
`core.input`.

```python
from appshell import Layer
from appshell.core.event import KeyPressEvent, on
from appshell.core.input import Key

class Editor(Layer):
    @on(KeyPressEvent)
    def key(self, event):
        if event.key == Key.ESCAPE:
            self.app.request_close()
            return True
```

For many event types, use `from appshell.core import event` and refer to classes as
`event.KeyPressEvent`, `event.MouseScrollEvent` and so on.

## Application imports

| 0.2.x | 0.3.0 |
| --- | --- |
| `appshell.get_app()`, `appshell.get_window()` | `Application.get()`, `Application.get().window`. Inside a layer use `self.app` and `self.app.window`. |
| `appshell.Clock`, `appshell.core.clock.Clock`, `appshell.LayerStack`, `appshell.Window` | `from appshell.core import Clock, LayerStack, Window` |
| `WindowSpec`, `GraphicsSpec`, `UISpec`, `FontSpec` | Import from `appshell.core.spec`. |
| `Event`, `EventCategory`, `EventDispatcher`, `on` and all event classes from `appshell` or `appshell.core.events` | Import from `appshell.core.event` (singular). |
| `Input`, `InputState`, `Key`, `Mod`, `MouseButton`, `CursorMode` | Import from `appshell.core.input`. |
| `appshell.HeadlessWindow` | `from appshell.platform import HeadlessWindow`. The desktop window remains in `appshell.platform.glfw`. |
| `appshell.Settings`, `appshell.paths` | `from appshell.storage import Settings, paths` |
| `app_home`, `app_root`, `data_path`, `resource_path`, `user_dir` | Use `paths` from `appshell.storage`, for example `paths.resource_path("logo.png")`. |
| `appshell.core.log`, `appshell.core.filedialog` | `from appshell import log, filedialog` |

## UI imports

Here `ui` means the package imported with `from appshell import ui`. Calls on a running
UI, such as `self.ui.notify(...)` and `self.ui.dialogs.open_file(...)`, stay the same.
You can still import `UI`, `Panel`, `imgui`, `appearance`, `dragdrop`, `icons` and `themes`
from `appshell.ui`.

| 0.2.x | 0.3.0 |
| --- | --- |
| Widget helpers such as `ui.primary_button`, `ui.font`, `ui.colors` | `from appshell.ui import widgets`, then `widgets.primary_button`, `widgets.font`, `widgets.colors` |
| `ui.accent`, `ui.color`, `ui.em`, `ui.fonts` | Use `ui.appearance`, for example `ui.appearance.em(2)`. |
| `ui.Theme` | `ui.themes.Theme` |
| `ui.FunctionPanel`, `ui.PanelManager`, `ui.LogPanel` | Use `ui.panels`, for example `ui.panels.LogPanel()`. |
| `ui.MenuBar`, `ui.Titlebar`, `ui.StatusBar`, `ui.DockSpace` | Import from `appshell.ui.chrome`. |
| `ui.Dialog`, `ui.Dialogs`, `ui.FileDialog` | Import from `appshell.ui.dialogs`. |
| `ui.Notifications`, `ui.Toast` | Import from `appshell.ui.notifications`. |
| `ui.Shortcut`, `ui.ShortcutRegistry`, `ui.parse_chord` | Import from `appshell.ui.shortcuts`. |
| `ui.UIBackend` | `from appshell.platform.imgui_backend import UIBackend` |
