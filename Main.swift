import SwiftUI
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) { NSApp.activate(ignoringOtherApps: true) }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { sender.windows.first(where: { $0.canBecomeMain })?.makeKeyAndOrderFront(nil) }
        return true
    }
}

@main
struct VideoDownloadApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    var body: some Scene {
        WindowGroup(Bundle.main.bundleIdentifier?.hasSuffix(".preview") == true ? "拾影下载预览版" : "拾影下载") { ContentView() }
            .defaultSize(width: 900, height: 620)
            .windowResizability(.contentMinSize)
            .commands {
                CommandGroup(replacing: .newItem) {
                    Button("添加链接…") { NotificationCenter.default.post(name: .shiyingAdd, object: nil) }.keyboardShortcut("n")
                    Button("粘贴链接并下载") { NotificationCenter.default.post(name: .shiyingPaste, object: nil) }.keyboardShortcut("v", modifiers: [.command, .shift])
                }
                CommandGroup(replacing: .appSettings) {
                    Button("下载设置…") { NotificationCenter.default.post(name: .shiyingSettings, object: nil) }.keyboardShortcut(",")
                }
            }
    }
}
