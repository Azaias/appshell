# Release notes

## Unreleased

Application paths have moved to `appshell.core.paths`. You can locate resources before
creating an application. An application with the UI disabled can now save and restore
window placement without loading `appshell.storage`.

### Import changes since 0.3.0

| 0.3.0 | After the change |
| --- | --- |
| `from appshell.storage import paths` | `from appshell.core import paths` |
| `from appshell.storage.paths import resource_path` | `from appshell.core.paths import resource_path` |
| `from appshell.storage import Settings` | Unchanged |
| `from appshell.storage.settings import Settings` | `from appshell.storage import Settings` |

The old import paths have been removed. Update imports when upgrading. Existing
`settings.json`, `window.json` and `layout.ini` files keep their locations and formats.
