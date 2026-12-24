loadTemplate("org.kde.plasma.desktop.defaultPanel")

const launchers = [
    "applications:com.cyberzro.center.desktop",
    "applications:com.brave.Browser.desktop",
    "applications:vscodium.desktop",
    "applications:org.kde.konsole.desktop",
    "preferred://filemanager",
    "applications:io.github.kolunmi.Bazaar.desktop"
];

for (const panel of panels()) {
    for (const widget of panel.widgets()) {
        if (widget.type === "org.kde.plasma.icontasks") {
            widget.currentConfigGroup = ["General"];
            widget.writeConfig("launchers", launchers);
            widget.reloadConfig();
        } else if (widget.type === "org.kde.plasma.kickoff") {
            widget.currentConfigGroup = ["General"];
            widget.writeConfig("icon", "cyberzro");
            widget.reloadConfig();
        }
    }
}

for (const desktop of desktops()) {
    desktop.wallpaperPlugin = "org.kde.image";
    desktop.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    desktop.writeConfig("Image", "file:///usr/share/wallpapers/CyberZro/");
}
