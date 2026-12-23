"""Show "Hulp op afstand" to people while the technical name stays LJPc-hulp-op-afstand.

RustDesk 1.5.3+ refuses to install under a name with spaces, because that name ends up in privileged
scripts (service, exe, folders, registry). Those keep the technical name, so installed clients are updated
in place and keep their ID. Only what people read changes: shortcuts, start menu, installed apps, window
titles, tray, texts and, on the Mac, the name under the icon.

  python apply.py source        in the RustDesk source tree, after the rdgen steps, before the build
  python apply.py bundle <app>  on the finished .app, before signing

Every replacement must match exactly the expected number of times, otherwise the build stops.
"""
import pathlib, plistlib, re, shutil, sys

TECH, SHOWN = "LJPc-hulp-op-afstand", "Hulp op afstand"
HERE = pathlib.Path(__file__).resolve().parent


def edit(path, *pairs):
    p = pathlib.Path(path)
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new, count in pairs:
        found = text.count(old)
        if found != count:
            sys.exit(f"{path}: expected {count}x, found {found}x: {old!r}")
        text = text.replace(old, new)
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    print("patched", path)


def edit_fn(path, signature, *pairs):
    """Like edit(), but only inside one top-level function."""
    p = pathlib.Path(path)
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if text.count(signature) != 1:
        sys.exit(f"{path}: function not found once: {signature}")
    start = text.index(signature)
    end = text.index("\n}\n", start) + 3
    body = text[start:end]
    for old, new, count in pairs:
        found = body.count(old)
        if found != count:
            sys.exit(f"{path} {signature}: expected {count}x, found {found}x: {old!r}")
        body = body.replace(old, new)
    text = text[:start] + body + text[end:]
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    print("patched", path, signature)


def source():
    edit("src/common.rs", (
        "pub fn get_app_name() -> String {\n",
        "/// The name people see. get_app_name() stays the technical name for files, services and registry.\n"
        "pub fn get_app_display_name() -> String {\n"
        "    let name = get_app_name();\n"
        f'    if name == "{TECH}" {{\n        "{SHOWN}".to_owned()\n    }} else {{\n        name\n    }}\n}}\n\n'
        "#[inline]\npub fn get_app_name() -> String {\n", 1))
    edit("src/lang.rs", ("let app_name = crate::get_app_name();", "let app_name = crate::get_app_display_name();", 1))
    edit("src/tray.rs", ("                crate::get_app_name(),\n", "                crate::get_app_display_name(),\n", 2))
    # window title of the Windows runner, also used to find the running window: must equal getWindowName() in Dart
    edit("src/flutter.rs", ("wide_string(&crate::get_app_name())", "wide_string(&crate::get_app_display_name())", 1))
    edit("flutter/lib/common.dart", (
        "  final name = bind.mainGetAppNameSync();\n  switch (overrideType ?? kWindowType) {",
        "  final appName = bind.mainGetAppNameSync();\n"
        f"  final name = appName == '{TECH}' ? '{SHOWN}' : appName;\n"
        "  switch (overrideType ?? kWindowType) {", 1))
    edit("src/core_main.rs", (".title(&config::APP_NAME.read().unwrap())", ".title(&crate::get_app_display_name())", 2))
    edit("src/platform/delegate.rs", ('&format!("Quit {}", crate::get_app_name())',
                                      '&format!("Quit {}", crate::get_app_display_name())', 1))

    win = "src/platform/windows.rs"
    shown = "    let display_name = crate::get_app_display_name();\n"
    tray = "{app_name} Tray.lnk"
    edit_fn(win, "fn get_install_info_with_subkey(", (
        'Programs\\\\{}",\n        crate::get_app_name()', 'Programs\\\\{}",\n        crate::get_app_display_name()', 1))
    edit_fn(win, "pub fn install_me(",
            ("    let app_name = crate::get_app_name();\n", "    let app_name = crate::get_app_name();\n" + shown, 1),
            ("{app_name}.lnk", "{display_name}.lnk", 9),
            (tray, "{display_name} Tray.lnk", 3),
            ("staged_tray_shortcut_commands(&app_name,", "staged_tray_shortcut_commands(&display_name,", 1),
            ("            tmp_path,\n            crate::get_app_name()\n", "            tmp_path,\n            display_name\n", 1),
            ('DisplayName /t REG_SZ /d \\"{app_name}\\"', 'DisplayName /t REG_SZ /d \\"{display_name}\\"', 1),
            ('Publisher /t REG_SZ /d \\"{app_name}\\"', 'Publisher /t REG_SZ /d \\"LJPc\\"', 1))
    # removal also clears the shortcuts and start menu folder of versions that still showed the technical name
    programs = "%PROGRAMDATA%\\\\Microsoft\\\\Windows\\\\Start Menu\\\\Programs"
    gone = lambda f: f'if exist \\"{f}\\" del /f /q \\"{f}\\"'
    edit_fn(win, "fn get_uninstall(",
            ("    let (subkey, path, start_menu, _) = get_install_info();\n",
             "    let (subkey, path, start_menu, _) = get_install_info();\n" + shown, 1),
            ('    if exist \\"%PUBLIC%',
             f'    if exist \\"{programs}\\\\{{app_name}}\\" rd /s /q \\"{programs}\\\\{{app_name}}\\"\n'
             f'    {gone("%PUBLIC%" + chr(92) * 2 + "Desktop" + chr(92) * 2 + "{display_name}.lnk")}\n'
             f'    {gone(programs + chr(92) * 2 + "Startup" + chr(92) * 2 + "{display_name} Tray.lnk")}\n'
             '    if exist \\"%PUBLIC%', 1))
    edit_fn(win, "pub fn uninstall_service(", (tray, "{display_name} Tray.lnk", 2),
            ("    let cmds = format!(", shown + "    let cmds = format!(", 1))
    edit_fn(win, "fn get_install_service_commands(", (tray, "{display_name} Tray.lnk", 1),
            ("    let app_name = crate::get_app_name();\n", "    let app_name = crate::get_app_name();\n" + shown, 1),
            ("staged_tray_shortcut_commands(&app_name,", "staged_tray_shortcut_commands(&display_name,", 1))
    edit_fn(win, "fn get_create_service(",
            ("    if stop {\n", "    if stop {\n    " + shown, 1), (tray, "{display_name} Tray.lnk", 2),
            ('", app_name = crate::get_app_name())\n    } else {', '")\n    } else {', 1))
    # Windows caches icons by path: a new file name makes shortcuts show the new icon right after an update.
    # Change this name (and the copy step in generator-windows.yml) whenever the icon changes.
    edit(win, ('"data\\\\flutter_assets\\\\assets\\\\icon.ico"', '"data\\\\flutter_assets\\\\assets\\\\hulp-op-afstand-2.ico"', 1))
    edit("flutter/lib/desktop/pages/install_page.dart",
         ("'Install {$appName} Printer'", f"'Install {{{SHOWN}}} Printer'", 1))
    # First start: install at once (Lars, 2026-12-23), so the customer finds the app back later and keeps the ID.
    # The app itself asks Windows for permission, so the prompt says "Hulp op afstand" by LJPc and not cmd.exe.
    # The installer closes every running copy; keep=<pid> spares the copy that waits here to open the installed app.
    # Refused or not allowed: the app starts without installation and does not ask a second time.
    # Opened again while installed: open the installed app (a second copy cannot reach its service and shows
    # "not connected"), after an update when this download is newer.
    edit(win, ("pub fn is_installed() -> bool {\n", '''pub fn install_on_first_start() -> ResultType<()> {
    if !is_installed() || crate::ui_interface::is_installed_lower_version() {
        if let Err(err) = install_and_wait() {
            if !is_installed() {
                return Err(err);
            }
            log::warn!("Not updated, opening the installed version: {err:#}");
        }
        if !is_installed() {
            bail!("the installer ended without an installed app");
        }
        std::thread::sleep(std::time::Duration::from_secs(1));
    }
    let (_, _, _, installed) = get_install_info();
    std::process::Command::new(installed).spawn()?;
    Ok(())
}

fn install_and_wait() -> ResultType<()> {
    let args = format!("--silent-install keep={}", get_current_pid());
    installer_shell::launch_elevated(&std::env::current_exe()?, &args, true)?.wait()?;
    Ok(())
}

pub fn is_installed() -> bool {
''', 1))
    # without this flag Windows shows its own error where installing is blocked, and the app waits behind it
    edit("src/platform/windows/installer_shell.rs", (
        "    info.lpVerb = PCWSTR(verb.as_ptr());\n",
        "    if quiet {\n        info.fMask |= Shell::SEE_MASK_FLAG_NO_UI;\n    }\n    info.lpVerb = PCWSTR(verb.as_ptr());\n", 1), (
        "    let parameters = wide_string(parameters);\n    let mut info",
        "    let quiet = parameters.contains(\" keep=\");\n    let parameters = wide_string(parameters);\n    let mut info", 1))
    edit_fn(win, "fn get_before_uninstall(", (
        '        format!(" /FI \\"PID ne {}\\"", get_current_pid())\n',
        '        let waiting = std::env::args()\n'
        '            .find_map(|arg| arg.strip_prefix("keep=").and_then(|pid| pid.parse::<u32>().ok()))\n'
        '            .map(|pid| format!(" /FI \\"PID ne {pid}\\""))\n'
        '            .unwrap_or_default();\n'
        '        format!(" /FI \\"PID ne {}\\"{waiting}", get_current_pid())\n', 1))
    edit("src/core_main.rs", ("    hbb_common::init_log(false, &log_name);\n", '''    hbb_common::init_log(false, &log_name);

    #[cfg(windows)]
    if std::env::args().len() == 1
        && std::env::var_os("LJPC_INSTALL_ASKED").is_none()
        && !config::is_disable_installation()
        && !crate::platform::is_cur_exe_the_installed()
    {
        // inherited by every process started from here, so the question comes once
        std::env::set_var("LJPC_INSTALL_ASKED", "1");
        match crate::platform::windows::install_on_first_start() {
            Ok(()) => return None,
            Err(err) => {
                log::warn!("Not installed on first start, running without installation: {err:#}");
                _is_quick_support = false;
                crate::portable_service::client::set_quick_support(false);
            }
        }
    }
''', 1))
    # msi installations are found by their name in the list of installed apps: accept the old and the new one
    edit("src/platform/windows/msi_registry.rs", (
        "Ok(display_name) => Ok(display_name.eq_ignore_ascii_case(app_name)),",
        "Ok(display_name) => Ok(display_name.eq_ignore_ascii_case(app_name)\n"
        "            || display_name.eq_ignore_ascii_case(&crate::get_app_display_name())),", 1))

    # msi: the texts and the product name; exe, folder, service and upgrade code keep the technical name
    edit("res/msi/Package/Package.wxs", ('<Package Name="$(var.Product)"', f'<Package Name="{SHOWN}"', 1))
    edit("res/msi/Package/Components/Folders.wxs",
         ('<Directory Id="App.StartMenu" Name="$(var.Product)" />', f'<Directory Id="App.StartMenu" Name="{SHOWN}" />', 1))
    edit("res/msi/Package/Components/RustDesk.wxs",
         ('Property="ShortcutName" Value="$(var.Product) Tray"', f'Property="ShortcutName" Value="{SHOWN} Tray"', 1))
    edit("res/msi/preprocess.py",
         ("replace_app_name_in_langs(args.app_name)", f'replace_app_name_in_langs("{SHOWN}")', 1),
         ('<?define Description="{args.app_name} Installer" ?>', f'<?define Description="{SHOWN} Installer" ?>', 1),
         ("    update_license_file(app_name)\n", f'    update_license_file("{SHOWN}")\n', 1))

    # texts in which the rdgen steps already filled in the technical name ("Over ...", the msi licence)
    for p in (*pathlib.Path("src/lang").glob("*.rs"), pathlib.Path("res/msi/Package/License.rtf")):
        raw = p.read_bytes()
        if TECH.encode() in raw:
            p.write_bytes(raw.replace(TECH.encode(), SHOWN.encode()))
            print("patched", p)

    # file properties: what Task Manager, the taskbar and UAC show (rdgen has filled in the technical name)
    if sys.platform == "win32":
        for toml in ("Cargo.toml", "libs/portable/Cargo.toml"):
            edit(toml, (f'ProductName = "{TECH}"', f'ProductName = "{SHOWN}"', 1),
                 (f'FileDescription = "{TECH}"', f'FileDescription = "{SHOWN}"', 1))
        edit("flutter/windows/runner/Runner.rc",
             (f'"FileDescription", "{TECH}"', f'"FileDescription", "{SHOWN}"', 1),
             (f'"ProductName", "{TECH}"', f'"ProductName", "{SHOWN}"', 1))
        for src, dst in (("icon.ico", "res/icon.ico"), ("icon.ico", "flutter/windows/runner/resources/app_icon.ico"),
                         ("tray-icon.ico", "res/tray-icon.ico")):
            shutil.copyfile(HERE / src, dst)
    else:
        # template images: macOS only uses the transparency and colours them for the menu bar itself
        for dst in ("res/mac-tray-dark-x2.png", "res/mac-tray-light-x2.png"):
            shutil.copyfile(HERE / "mac-tray.png", dst)
        shutil.copyfile(HERE / "icon.svg", "flutter/assets/icon.svg")


def bundle(app):
    """The .app keeps its technical file name; Finder, Dock and Launchpad show the localized name. That only works
    when CFBundleDisplayName in Info.plist equals the file name."""
    app = pathlib.Path(app)
    if app.name != f"{TECH}.app":
        sys.exit(f"unexpected bundle name {app.name}")
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    if info.get("CFBundleDisplayName") != TECH:
        sys.exit(f"CFBundleDisplayName is {info.get('CFBundleDisplayName')!r}, expected {TECH!r}")
    info["LSHasLocalizedDisplayName"] = True
    info["CFBundleDevelopmentRegion"] = "en"
    plist.write_bytes(plistlib.dumps(info))
    for lang in ("en", "nl"):
        folder = app / f"Contents/Resources/{lang}.lproj"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "InfoPlist.strings").write_text(
            f'"CFBundleDisplayName" = "{SHOWN}";\n"CFBundleName" = "{SHOWN}";\n', encoding="utf-8")
    print("localized name set in", app)


if __name__ == "__main__":
    if sys.argv[1:] == ["source"]:
        source()
    elif len(sys.argv) == 3 and sys.argv[1] == "bundle":
        bundle(sys.argv[2])
    else:
        sys.exit(__doc__)
