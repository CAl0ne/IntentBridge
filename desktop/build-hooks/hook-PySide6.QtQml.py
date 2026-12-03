"""Bundle the QML modules this desktop UI uses, without browser/3D runtimes."""
from pathlib import Path
from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
qml_binaries, qml_datas = pyside6_library_info.collect_qtqml_files()
qml_root = Path(pyside6_library_info.location['QmlImportsPath'])

def used(entry):
    parts = Path(entry[0]).relative_to(qml_root).parts
    return parts[0] == 'QtQml' or (parts[0] == 'QtQuick' and
        (len(parts) == 2 and Path(entry[0]).is_file() or parts[1] in {'Controls', 'Templates', 'Layouts', 'Effects', 'Window', 'Shapes'}))

binaries += [entry for entry in qml_binaries if used(entry)]
datas += [entry for entry in qml_datas if used(entry)]
