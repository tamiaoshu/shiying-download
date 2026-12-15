import AppKit

// 在项目根目录运行 swift Icon.swift，由同一张原稿生成各平台的图标。
let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
let iconset = root.appendingPathComponent("build/AppIcon.iconset")
try FileManager.default.createDirectory(at: iconset, withIntermediateDirectories: true)
let master = NSImage(contentsOf: root.appendingPathComponent("AppIcon.png"))!
func png(_ pixels: Int, inset: Bool = false) -> Data {
    let image = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)
    NSGraphicsContext.current?.imageInterpolation = .high
    let margin = inset ? (CGFloat(pixels) * 0.08).rounded() : 0
    master.draw(in: NSRect(x: 0, y: 0, width: pixels, height: pixels).insetBy(dx: margin, dy: margin))
    NSGraphicsContext.restoreGraphicsState()
    return image.representation(using: .png, properties: [:])!
}

for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let file = "icon_\(size)x\(size)\(scale == 1 ? "" : "@2x").png"
        try png(size * scale, inset: true).write(to: iconset.appendingPathComponent(file))
    }
}
let iconutil = Process()
iconutil.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
iconutil.arguments = ["-c", "icns", iconset.path, "-o", "AppIcon.icns"]
try iconutil.run()
iconutil.waitUntilExit()
guard iconutil.terminationStatus == 0 else { exit(1) }

// Windows 10 和 11 的 ICO 容器可以直接嵌入不同尺寸的 PNG。
let sizes = [16, 24, 32, 48, 64, 128, 256]
var header = Data([0, 0, 1, 0, UInt8(sizes.count), 0])
var content = Data()
for size in sizes {
    let bytes = png(size)
    let dimension = UInt8(truncatingIfNeeded: size)
    header.append(contentsOf: [dimension, dimension, 0, 0, 1, 0, 32, 0])
    for field in [bytes.count, 6 + sizes.count * 16 + content.count] {
        withUnsafeBytes(of: UInt32(field).littleEndian) { header.append(contentsOf: $0) }
    }
    content.append(bytes)
    if [16, 32, 48, 128].contains(size) {
        try bytes.write(to: root.appendingPathComponent("windows/browser-extension/icon\(size).png"))
    }
}
try (header + content).write(to: root.appendingPathComponent("windows/icon.ico"))
try png(512).write(to: root.appendingPathComponent("windows/icon.png"))
try png(192).write(to: root.appendingPathComponent("docs/icon.png"))
