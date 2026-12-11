import AppKit
let size = 1024
let image = NSImage(size: NSSize(width: size, height: size))
image.lockFocus()
NSColor(calibratedRed: 0.04, green: 0.39, blue: 0.38, alpha: 1).setFill()
NSBezierPath(roundedRect: NSRect(x: 34, y: 34, width: 956, height: 956), xRadius: 210, yRadius: 210).fill()
NSColor.white.withAlphaComponent(0.17).setFill()
NSBezierPath(roundedRect: NSRect(x: 236, y: 280, width: 552, height: 470), xRadius: 70, yRadius: 70).fill()
let path = NSBezierPath()
path.lineWidth = 57
path.lineCapStyle = .round
path.lineJoinStyle = .round
path.move(to: NSPoint(x: 512, y: 727)); path.line(to: NSPoint(x: 512, y: 414))
path.move(to: NSPoint(x: 389, y: 530)); path.line(to: NSPoint(x: 512, y: 407)); path.line(to: NSPoint(x: 635, y: 530))
path.move(to: NSPoint(x: 311, y: 347)); path.line(to: NSPoint(x: 311, y: 265)); path.line(to: NSPoint(x: 713, y: 265)); path.line(to: NSPoint(x: 713, y: 347))
NSColor.white.setStroke(); path.stroke()
image.unlockFocus()
let bitmap = NSBitmapImageRep(data: image.tiffRepresentation!)!
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
