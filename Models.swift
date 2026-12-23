import SwiftUI
import AppKit

struct MediaFile: Codable, Identifiable {
    let path: String
    let bytes: Int64
    let width: Int?
    let height: Int?
    let duration: Double?
    let audio: Bool?
    let thumbnail: String?
    var id: String { path }
    var name: String { URL(fileURLWithPath: path).lastPathComponent }
    var detail: String {
        var values = [String]()
        if let w = width, let h = height { values.append("\(w) × \(h)") }
        if let d = duration { values.append(String(format: "%d:%02d", Int(d) / 60, Int(d) % 60)) }
        values.append(ByteCountFormatter.string(fromByteCount: bytes, countStyle: .file))
        if audio == false { values.append("无音轨") }
        return values.joined(separator: " · ")
    }
}

struct DownloadRow: Codable, Identifiable {
    var id = UUID()
    var platform: String
    var url: String
    var state = "等待下载"
    var active = false
    var finished = false
    var failed = false
    var cancelled = false
    var received: Int64 = 0
    var files: [MediaFile] = []
    var seriesTitle: String? = nil
    // 来自同一次目录解析，不能从 GoodShort 网址里的章节名推测集号。
    var dramaKey: String? = nil
    var dramaNumber: Int? = nil
    var collectionKey: String? = nil
    var collectionPosition: Int? = nil
    var title: String { files.first?.name ?? "\(platform)视频" }
    var tiktokSeriesID: String? {
        guard platform == "TikTok短剧", let source = URL(string: url), source.host == "www.tiktok.com" else { return nil }
        let parts = source.path.split(separator: "/")
        guard parts.count == 4, parts[0] == "shortdrama", parts[1] == "episode" else { return nil }
        return String(parts[2])
    }
    private var netShortEpisode: (id: String, number: Int)? {
        let prefix = "https://netshort.com/episode/x-"
        guard platform == "NetShort 短剧", url.hasPrefix(prefix) else { return nil }
        let parts = String(url.dropFirst(prefix.count)).components(separatedBy: "-ep-")
        guard parts.count == 2, (15...20).contains(parts[0].count),
              parts[0].allSatisfy({ $0.isASCII && $0.isNumber }),
              let number = Int(parts[1]), (1...9999).contains(number) else { return nil }
        // 19 位剧集编号始终用字符串，避免转为数字时丢失精度。
        return (parts[0], number)
    }
    var shortDramaSeriesKey: String? {
        if let dramaKey, dramaNumber != nil { return dramaKey }
        if let id = tiktokSeriesID { return "TikTok-\(id)" }
        if let episode = netShortEpisode { return "NetShort-\(episode.id)" }
        guard platform == "DramaGo 短剧", let source = URL(string: url), source.host == "dramago.watch" else { return nil }
        let parts = source.path.split(separator: "/")
        guard parts.count == 3, parts[0] == "drama", parts[2].hasPrefix("ep-") else { return nil }
        return "DramaGo-\(parts[1])"
    }
    var episodeNumber: Int? {
        if let collectionPosition { return collectionPosition }
        if let dramaNumber { return dramaNumber }
        if let episode = netShortEpisode { return episode.number }
        guard let component = URL(string: url)?.lastPathComponent else { return nil }
        return Int(component.hasPrefix("ep-") ? String(component.dropFirst(3)) : component)
    }
    var groupKey: String? { collectionKey ?? shortDramaSeriesKey }

    func matches(_ query: String) -> Bool {
        query.isEmpty || [title, url, platform, seriesTitle ?? ""].contains { $0.localizedCaseInsensitiveContains(query) }
    }
}

struct DownloadSeries {
    let episodes: [DownloadRow]

    var orderedEpisodes: [DownloadRow] {
        episodes.sorted { ($0.episodeNumber ?? Int.max) < ($1.episodeNumber ?? Int.max) }
    }

    var title: String {
        episodes.lazy.compactMap(\.seriesTitle).first { !$0.isEmpty }
            ?? episodes.first?.groupKey ?? "剧集"
    }

    var unit: String { episodes.first?.collectionKey == nil ? "集" : "个作品" }

    var status: String {
        var completed = 0, failed = 0, active = 0, waiting = 0, stopped = 0
        for episode in episodes {
            if episode.active { active += 1 }
            else if episode.failed { failed += 1 }
            else if episode.cancelled { stopped += 1 }
            else if episode.finished { completed += 1 }
            else { waiting += 1 }
        }
        let counts = [(completed, "已完成"), (active, "下载中"), (waiting, "等待"), (failed, "失败"), (stopped, "已停止")]
        return counts.filter { $0.0 > 0 }.map { "\($0.0) \(unit)\($0.1)" }.joined(separator: " · ")
    }
}

enum DownloadListEntry: Identifiable {
    case task(DownloadRow)
    case series(String, DownloadSeries)

    enum ID: Hashable { case task(UUID), series(String) }

    var id: ID {
        switch self {
        case let .task(row): return .task(row.id)
        case let .series(key, _): return .series(key)
        }
    }

    static func grouped(_ rows: [DownloadRow], matching query: String) -> [Self] {
        var groups: [String: [DownloadRow]] = [:]
        for row in rows {
            if let key = row.groupKey { groups[key, default: []].append(row) }
        }
        var emitted = Set<String>()
        return rows.compactMap { row in
            guard let key = row.groupKey, let episodes = groups[key], episodes.count > 1 || row.collectionKey != nil else {
                return row.matches(query) ? .task(row) : nil
            }
            guard emitted.insert(key).inserted else { return nil }
            let series = DownloadSeries(episodes: episodes)
            guard query.isEmpty || series.title.localizedCaseInsensitiveContains(query) || episodes.contains(where: { $0.matches(query) }) else { return nil }
            return .series(key, series)
        }
    }
}

struct RecentFile: Codable, Identifiable {
    let file: MediaFile
    let platform: String
    let date: Date
    var id: String { file.path }
}

struct TikTokSeries: Decodable {
    let title: String
    let total: Int
    let links: [String]
    let source: String?
    let official_count: Int?

    var supportsRange: Bool {
        ["NetShort", "DramaBox", "GoodShort", "ShortMax"].contains(source ?? "")
    }

    var sourceNote: String {
        let available = official_count.map { "官网开放 \($0) 集。" } ?? ""
        let player = source == "ShortMax" ? "通过第三方片源 DramaFren 匹配视频。" : "缺少视频时尝试第三方片源 DramaFren。"
        return available + player
    }

    func selectedLinks(_ range: String) -> [String]? {
        let input = range.trimmingCharacters(in: .whitespacesAndNewlines)
        guard supportsRange, !input.isEmpty else { return links }
        let bounds = input.components(separatedBy: CharacterSet(charactersIn: "-–—至－"))
            .map { $0.trimmingCharacters(in: .whitespaces) }
        guard (1...2).contains(bounds.count),
              bounds.allSatisfy({ !$0.isEmpty && $0.allSatisfy { $0.isASCII && $0.isNumber } }),
              let first = Int(bounds[0]), let last = Int(bounds.last!),
              first >= 1, last >= first, last <= links.count else { return nil }
        return Array(links[(first - 1)..<last])
    }
}

struct VideoCollection: Decodable {
    let key: String
    let title: String
    let platform: String
    let links: [String]
}

private struct VideoCollectionLookup: Decodable {
    let collection: VideoCollection?
    let browser_video: URL?
}

struct TikTokTitleMatch: Decodable, Identifiable {
    let id: String
    let title: String
    let url: String
    let local: Bool
    let total: Int?
}

struct TikTokTitleSearchResult: Decodable {
    let results: [TikTokTitleMatch]
    let notice: String?
}

private struct TikTokSeriesError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

final class LineReader {
    private var buffer = Data()
    private let receive: (Data) -> Void
    init(receive: @escaping (Data) -> Void) { self.receive = receive }
    func append(_ data: Data) {
        buffer.append(data)
        while let end = buffer.firstIndex(of: 10) {
            let line = Data(buffer[..<end]); buffer.removeSubrange(...end); receive(line)
        }
    }
}

private final class DownloadProcess {
    let id: UUID
    let seriesID: String?
    let seriesTitle: String?
    let task = Process()

    init(row: DownloadRow?, seriesTitle: String?) {
        id = row?.id ?? UUID()
        seriesID = row?.shortDramaSeriesKey
        self.seriesTitle = seriesTitle
    }
}

final class DownloadModel: ObservableObject {
    private static let tiktokParallelLimit = 3
    @Published var rows: [DownloadRow] = []
    @Published var recents: [RecentFile] = []
    @Published var output: String
    @Published var busy = false
    @Published var refreshing = false
    @Published var loginFeedback = ""
    private var loginProgress = ""
    let chromeApp = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.google.Chrome")
    @Published var resolving = 0
    @Published var paused = UserDefaults.standard.bool(forKey: "queuePaused")
    @Published var message = ""
    @Published var isError = false
    @Published var useBrowserLogin = UserDefaults.standard.object(forKey: "useBrowserLogin") as? Bool ?? true
    @Published var cookieFile = ""
    private var awaitingTikTokBrowserReturn = false
    private var checkingLocalTikTok = false
    private var activeObserver: NSObjectProtocol?
    private var downloads: [UUID: DownloadProcess] = [:]
    private var closing = false
    private var resolvers: [UUID: Process] = [:]
    private let runtimeBin = Bundle.main.resourceURL?.appendingPathComponent("runtime/bin", isDirectory: true)
    private var bundledPython: String? {
        guard let path = runtimeBin?.appendingPathComponent("python3.11").path,
              FileManager.default.isExecutableFile(atPath: path) else { return nil }
        return path
    }
    var python: String {
        bundledPython ?? ProcessInfo.processInfo.environment["SHIYING_PYTHON"]
            ?? NSHomeDirectory() + "/.hermes/hermes-agent/venv/bin/python3"
    }
    private let isPreview = Bundle.main.bundleIdentifier?.hasSuffix(".preview") == true
    static let appName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String ?? "黑喵下崽"
    let support: URL

    init() {
        // 支持目录仍使用原名，沿用已保存的登录配置和下载历史。
        let isRepair = Bundle.main.bundleIdentifier?.hasSuffix(".repair.preview") == true
        let name = isRepair ? Self.appName : (isPreview ? "拾影下载预览版" : "拾影下载")
        support = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("Library/Application Support/\(name)", isDirectory: true)
        let fallback = NSHomeDirectory() + "/Downloads/" + Self.appName
        if let data = try? Data(contentsOf: support.appendingPathComponent("preferences.json")),
           let saved = try? JSONSerialization.jsonObject(with: data) as? [String: String] {
            output = saved["outputDirectory"] ?? fallback
            cookieFile = saved["cookieFile"] ?? ""
        } else { output = fallback }
        if let data = UserDefaults.standard.data(forKey: "recentFiles"), let value = try? JSONDecoder().decode([RecentFile].self, from: data) { recents = value }
        if let data = UserDefaults.standard.data(forKey: "queueRowsV2"), let value = try? JSONDecoder().decode([DownloadRow].self, from: data) {
            rows = value.map { item in
                var row = item
                row.active = false
                if !row.finished { row.state = "等待下载"; row.received = 0 }
                return row
            }
        }
        reloadHistory()
        savePreferences()
        activeObserver = NotificationCenter.default.addObserver(
            forName: NSApplication.didBecomeActiveNotification, object: nil, queue: .main
        ) { [weak self] _ in
            self?.handleAppBecameActive()
        }
        DispatchQueue.main.async { [weak self] in
            self?.checkLocalTikTok(autoTriggered: true)
        }
    }

    var status: String {
        if isError && !message.isEmpty { return message }
        if refreshing { return loginProgress }
        if resolving > 0 { return "正在添加链接…" }
        let active = rows.filter(\.active)
        if let current = active.first {
            let label = active.count > 1 ? "\(current.platform) · \(active.count) 集下载中" : "\(current.platform)下载中"
            return label + (paused ? " · 完成后暂停队列" : "")
        }
        let pending = rows.filter { !$0.finished }.count
        if paused && pending > 0 { return "队列已暂停 · \(pending) 项等待" }
        if rows.isEmpty { return message.isEmpty ? "没有下载" : message }
        let completed = rows.filter { $0.finished && !$0.failed && !$0.cancelled }.count
        let failed = rows.filter { $0.failed }.count
        return failed > 0 ? "\(completed) 项完成 · \(failed) 项未完成" : pending > 0 ? "\(pending) 项等待下载" : "已完成 \(completed) 个下载"
    }

    func savePreferences() {
        UserDefaults.standard.set(output, forKey: "outputDirectory")
        UserDefaults.standard.set(useBrowserLogin, forKey: "useBrowserLogin")
        try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        var payload = ["outputDirectory": output]
        if !cookieFile.isEmpty { payload["cookieFile"] = cookieFile }
        if let data = try? JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted]) {
            try? data.write(to: support.appendingPathComponent("preferences.json"), options: .atomic)
        }
    }

    private func handleAppBecameActive() {
        guard awaitingTikTokBrowserReturn, !closing else { return }
        awaitingTikTokBrowserReturn = false
        checkLocalTikTok(autoTriggered: true)
    }

    func openTikTokInBrowser(targetURL: String? = nil) {
        let failedEpisodeURL = rows.first(where: {
            $0.failed && $0.platform.contains("TikTok") && $0.url.hasPrefix("https://")
        })?.url
        let raw = targetURL ?? failedEpisodeURL ?? "https://www.tiktok.com/"
        guard let url = URL(string: raw), url.scheme == "https",
              let host = url.host, host == "tiktok.com" || host.hasSuffix(".tiktok.com") else { return }
        let opened = NSWorkspace.shared.open(url)
        awaitingTikTokBrowserReturn = opened
        isError = !opened
        message = opened ? "已在默认浏览器打开 TikTok，切回黑喵下崽时会核对本地分集。" : "未能打开默认浏览器。"
    }

    func checkLocalTikTok(autoTriggered: Bool = false) {
        guard !closing, !checkingLocalTikTok else { return }
        let failed = rows.filter { $0.failed && !$0.active && $0.tiktokSeriesID != nil }
        guard !failed.isEmpty else { return }
        let ids = Set(failed.map(\.id))
        let folder = output
        checkingLocalTikTok = true
        resolve(["mode": "check_local_tiktok", "output": folder, "text": failed.map(\.url).joined(separator: "\n")]) { [weak self] records in
            guard let self, !self.closing else { return }
            self.checkingLocalTikTok = false
            guard folder == self.output else { return }
            let report = records?.first { $0["event"] as? String == "local_tiktok" }
            let matches = report?["matches"] as? [[String: Any]] ?? []
            let byURL = Dictionary(uniqueKeysWithValues: matches.compactMap { result in
                (result["url"] as? String).map { ($0, result) }
            })
            var found = 0
            for index in self.rows.indices where ids.contains(self.rows[index].id) &&
                self.rows[index].failed && !self.rows[index].active {
                if let result = byURL[self.rows[index].url] {
                    self.applyResult(result, at: index)
                    found += 1
                }
            }
            if found > 0 {
                self.isError = false
                self.message = "已找到并复用 \(found) 集本地视频。"
                self.persist()
            } else if !autoTriggered {
                self.isError = true
                self.message = report == nil ? "本地分集核对失败。" : "下载目录里没有与失败任务匹配的有效分集。"
            }
        }
    }

    func chooseCookieFile() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        panel.prompt = "导入 Cookie 文件"
        if panel.runModal() == .OK, let url = panel.url {
            cookieFile = url.path
            savePreferences()
            isError = false
            message = "已启用 Cookie 文件：\(url.lastPathComponent)"
        }
    }

    func clearCookieFile() {
        cookieFile = ""
        savePreferences()
    }
    func persist() {
        if let data = try? JSONEncoder().encode(rows) { UserDefaults.standard.set(data, forKey: "queueRowsV2") }
        if let data = try? JSONEncoder().encode(recents) { UserDefaults.standard.set(data, forKey: "recentFiles") }
        UserDefaults.standard.set(paused, forKey: "queuePaused")
    }
    func reloadHistory() {
        // 命令行与窗口的真实成片共用历史，仍保留旧版记录的原始路径。
        let folder = support.appendingPathComponent("History", isDirectory: true)
        let records = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        var known = Set(recents.map { $0.file.path })
        let formatter = ISO8601DateFormatter(); formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        for url in records.filter({ $0.pathExtension == "json" }).sorted(by: { $0.lastPathComponent > $1.lastPathComponent }).prefix(300) {
            guard let bytes = try? Data(contentsOf: url),
                  let record = try? JSONSerialization.jsonObject(with: bytes) as? [String: Any],
                  let results = record["results"] as? [[String: Any]] else { continue }
            let date = formatter.date(from: record["created_at"] as? String ?? "") ?? .distantPast
            for result in results {
                guard let files = result["files"], let data = try? JSONSerialization.data(withJSONObject: files),
                      let values = try? JSONDecoder().decode([MediaFile].self, from: data) else { continue }
                for file in values where known.insert(file.path).inserted {
                    recents.append(RecentFile(file: file, platform: result["platform"] as? String ?? "视频", date: date))
                }
            }
        }
        recents = Array(recents.sorted(by: { $0.date > $1.date }).prefix(300))
    }
    func chooseFolder() {
        let panel = NSOpenPanel(); panel.canChooseFiles = false; panel.canChooseDirectories = true
        panel.canCreateDirectories = true; panel.allowsMultipleSelection = false; panel.prompt = "保存到这里"
        panel.directoryURL = URL(fileURLWithPath: output)
        if panel.runModal() == .OK, let url = panel.url { output = url.path; savePreferences() }
    }
    func openFolder() {
        do { try FileManager.default.createDirectory(atPath: output, withIntermediateDirectories: true); NSWorkspace.shared.open(URL(fileURLWithPath: output)) }
        catch { message = "无法打开目录，请在设置中重新选择。"; isError = true }
    }
    func reveal(_ file: MediaFile) {
        guard FileManager.default.fileExists(atPath: file.path) else { message = "文件已被移动或删除。"; isError = true; return }
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: file.path)])
    }
    func play(_ file: MediaFile) {
        guard FileManager.default.fileExists(atPath: file.path) else { message = "文件已被移动或删除。"; isError = true; return }
        NSWorkspace.shared.open(URL(fileURLWithPath: file.path))
    }
    func paste() {
        guard let text = NSPasteboard.general.string(forType: .string), !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            message = "剪贴板里没有视频链接。"; isError = true; return
        }
        enqueue(text)
    }

    // 解析在独立的短进程中完成，因此下载中也能继续添加任务。
    func enqueue(_ text: String, seriesTitle: String? = nil) {
        guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        resolving += 1; isError = false; message = ""
        resolve(["mode": "resolve", "text": text]) { [weak self] records in
            guard let self, !self.closing else { return }
            self.resolving = max(0, self.resolving - 1)
            guard let records else {
                self.message = "无法启动链接解析，请重新打开软件。"; self.isError = true; return
            }
            let response = records.first(where: { $0["event"] as? String == "resolved" })
            let links = response?["links"] as? [[String: String]] ?? []
            let warning = response?["message"] as? String ?? ""
            if links.isEmpty {
                self.message = warning.isEmpty ? "没有找到可下载的作品链接，请检查后重新粘贴。" : warning
                self.isError = true
                return
            }
            var added = 0
            var queued = Set(self.rows.filter { !$0.finished }.map(\.url))
            let destination = URL(fileURLWithPath: self.output).resolvingSymlinksInPath().pathComponents
            for item in links {
                guard let url = item["url"], queued.insert(url).inserted else { continue }
                let platform = item["platform"] ?? "视频"
                let row = DownloadRow(platform: platform, url: url, seriesTitle: seriesTitle,
                                      dramaKey: item["dramaKey"], dramaNumber: item["dramaNumber"].flatMap(Int.init))
                if row.shortDramaSeriesKey != nil, seriesTitle != nil {
                    let previous = self.rows.lastIndex { $0.url == url && $0.finished }
                    if let previous {
                        let old = self.rows[previous]
                        if !old.failed, !old.cancelled, !old.files.isEmpty,
                           old.files.allSatisfy({ file in
                               FileManager.default.fileExists(atPath: file.path) &&
                               URL(fileURLWithPath: file.path).resolvingSymlinksInPath().pathComponents.starts(with: destination)
                           }) { continue }
                        self.rows[previous].seriesTitle = seriesTitle
                        self.rows[previous].dramaKey = row.dramaKey
                        self.rows[previous].dramaNumber = row.dramaNumber
                        self.resetForRetry(previous)
                        added += 1
                        continue
                    }
                }
                self.rows.append(row)
                added += 1
            }
            self.message = added > 0 ? "已加入 \(added) 个任务" : "链接已完成或已在队列中。"
            if !warning.isEmpty { self.message += " " + warning; self.isError = true }
            self.persist(); self.runNext()
        }
    }

    func lookupTikTokSeries(_ text: String) async throws -> TikTokSeries {
        try await tiktokRequest("tiktok_series", parameters: ["text": text, "use_browser": useBrowserLogin ? "true" : "false"],
                                fallback: "短剧识别未完成，请重试。")
    }

    @MainActor
    func lookupCollection(_ text: String) async throws -> VideoCollection {
        let fallback = "合集识别未完成，请重试或粘贴合集页链接。"
        var parameters = ["text": text, "use_browser": useBrowserLogin ? "true" : "false"]
        let response: VideoCollectionLookup = try await tiktokRequest("video_collection", parameters: parameters, fallback: fallback)
        if let collection = response.collection { return collection }
        try Task.checkCancellation()
        if let video = response.browser_video, let playlist = try await CollectionPage().playlist(for: video) {
            guard !playlist.isEmpty else { throw TikTokSeriesError(message: "这条 TikTok 作品没有公开的创作者合集。") }
            parameters["text"] = video.absoluteString
            parameters["browser_playlist"] = playlist
            let resolved: VideoCollectionLookup = try await tiktokRequest("video_collection", parameters: parameters, fallback: fallback)
            if let collection = resolved.collection { return collection }
        }
        throw TikTokSeriesError(message: fallback)
    }

    func enqueueCollection(_ collection: VideoCollection) {
        guard !closing else { return }
        let destination = URL(fileURLWithPath: output).resolvingSymlinksInPath().pathComponents
        var seen = Set<String>()
        var added = 0
        for (index, url) in collection.links.enumerated() where seen.insert(url).inserted {
            let position = index + 1
            if let previous = rows.lastIndex(where: { $0.url == url && $0.collectionKey == collection.key }) {
                let row = rows[previous]
                rows[previous].seriesTitle = collection.title
                rows[previous].collectionPosition = position
                guard row.finished, !row.active else { continue }
                if !row.failed, !row.cancelled, !row.files.isEmpty, row.files.allSatisfy({ file in
                    FileManager.default.fileExists(atPath: file.path) &&
                    URL(fileURLWithPath: file.path).resolvingSymlinksInPath().pathComponents.starts(with: destination)
                }) { continue }
                resetForRetry(previous)
            } else {
                rows.append(DownloadRow(platform: collection.platform, url: url, seriesTitle: collection.title,
                                        collectionKey: collection.key, collectionPosition: position))
            }
            added += 1
        }
        message = added > 0 ? "已加入 \(added) 个合集作品" : "合集作品已完成或已在队列。"
        isError = false
        persist(); runNext()
    }

    func searchTikTokSeries(_ title: String) async throws -> TikTokTitleSearchResult {
        var seen = Set<String>()
        let known = rows.compactMap { row -> [String: String]? in
            guard let id = row.tiktokSeriesID, let title = row.seriesTitle, !title.isEmpty, seen.insert(id).inserted else { return nil }
            return ["id": id, "title": title]
        }
        return try await tiktokRequest("tiktok_series_search", parameters: ["text": title, "known": known],
                                       fallback: "剧名搜索未完成，请重试。")
    }

    private func tiktokRequest<Result: Decodable>(_ mode: String, parameters: [String: Any], fallback: String) async throws -> Result {
        var request = parameters
        request["mode"] = mode
        return try await withCheckedThrowingContinuation { continuation in
            resolve(request) { records in
                if let record = records?.first(where: { $0["event"] as? String == mode }),
                   let data = try? JSONSerialization.data(withJSONObject: record),
                   let result = try? JSONDecoder().decode(Result.self, from: data) {
                    continuation.resume(returning: result)
                } else {
                    let message = records?.first(where: { $0["event"] as? String == "error" })?["message"] as? String
                    continuation.resume(throwing: TikTokSeriesError(message: message ?? fallback))
                }
            }
        }
    }

    static func withSiteSession(_ request: [String: Any], cookieFile: String, row: DownloadRow? = nil) -> [String: Any] {
        var payload = request
        // 抖音同步只会读取 Chrome，导入的 TikTok 文件不能替用户打开它。
        if row?.platform != "抖音" && !cookieFile.isEmpty && payload["use_browser"] != nil {
            payload["use_browser"] = "true"
        }
        return payload
    }

    private func resolve(_ request: [String: Any], completion: @escaping ([[String: Any]]?) -> Void) {
        let payload = Self.withSiteSession(request, cookieFile: cookieFile)
        guard let runner = Bundle.main.url(forResource: "Runner", withExtension: "py"),
              let data = try? JSONSerialization.data(withJSONObject: payload) else { completion(nil); return }
        let identifier = UUID(), task = Process(), input = Pipe(), outputPipe = Pipe()
        task.executableURL = URL(fileURLWithPath: python); task.arguments = ["-u", runner.path]
        task.standardInput = input; task.standardOutput = outputPipe; task.standardError = FileHandle.nullDevice
        task.environment = environment()
        do {
            try task.run(); resolvers[identifier] = task
            try input.fileHandleForWriting.write(contentsOf: data + Data([10])); try input.fileHandleForWriting.close()
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                let bytes = outputPipe.fileHandleForReading.readDataToEndOfFile(); task.waitUntilExit()
                let records = bytes.split(separator: 10).compactMap { try? JSONSerialization.jsonObject(with: Data($0)) as? [String: Any] }
                DispatchQueue.main.async {
                    self?.resolvers.removeValue(forKey: identifier)
                    completion(records)
                }
            }
        } catch {
            if task.isRunning { task.terminate() }
            resolvers.removeValue(forKey: identifier)
            completion(nil)
        }
    }

    func runNext() {
        guard !closing, !paused else { return }
        while let row = rows.first(where: { !$0.finished && !$0.active }) {
            let current = downloads.values.first
            if let current {
                guard downloads.count < Self.tiktokParallelLimit,
                      current.seriesTitle != nil, let seriesID = current.seriesID,
                      seriesID == row.shortDramaSeriesKey else { return }
            }
            var request = ["mode": "download", "text": row.url, "output": output,
                           "use_browser": useBrowserLogin ? "true" : "false"]
            request["drama_key"] = row.dramaKey
            request["drama_number"] = row.dramaNumber.map(String.init)
            if let key = row.collectionKey {
                request["collection_key"] = key
                request["series_title"] = row.seriesTitle ?? row.platform + " 合集"
            } else if let current {
                request["series_title"] = current.seriesTitle
            } else if let seriesID = row.shortDramaSeriesKey {
                let episodes = rows.filter { $0.shortDramaSeriesKey == seriesID }
                request["series_title"] = episodes.lazy.compactMap(\.seriesTitle).first ?? (episodes.count > 1 ? "" : nil)
            }
            guard launch(request, row: row) else { return }
        }
    }
    func toggleQueue() { paused.toggle(); persist(); if !paused { runNext() } }
    func cancel(_ id: UUID) {
        guard let index = rows.firstIndex(where: { $0.id == id && !$0.finished }) else { return }
        rows[index].cancelled = true; rows[index].state = "已停止"; rows[index].finished = true
        stopDownload(id)
        persist(); runNext()
    }
    func retry(_ id: UUID) {
        guard let index = rows.firstIndex(where: { $0.id == id }), !rows[index].active else { return }
        resetForRetry(index)
        persist(); runNext()
    }
    func retryFailedEpisodes() {
        var queued = Set(rows.filter { !$0.finished || $0.active }.map { ($0.groupKey ?? "") + "\n" + $0.url })
        for index in rows.indices where rows[index].failed && !rows[index].active {
            guard let key = rows[index].groupKey else { continue }
            if queued.insert(key + "\n" + rows[index].url).inserted { resetForRetry(index) }
        }
        persist(); runNext()
    }
    private func resetForRetry(_ index: Int) {
        rows[index].finished = false; rows[index].failed = false; rows[index].cancelled = false
        rows[index].received = 0; rows[index].files = []; rows[index].state = "等待下载"
    }
    func remove(_ id: UUID) { stopDownload(id); rows.removeAll { $0.id == id }; persist(); runNext() }
    func clearCompleted() { rows.removeAll { $0.finished && !$0.active }; message = ""; persist() }
    enum LoginSite: String { case tiktok = "TikTok", douyin = "抖音" }

    func openLogin(_ site: LoginSite) {
        let url = URL(string: site == .tiktok ? "https://www.tiktok.com/" : "https://www.douyin.com/")!
        let workspace = NSWorkspace.shared
        loginFeedback = site == .tiktok ? "登录后回到这里，点「检查 TikTok 登录」。" : "在 Chrome 默认个人资料中登录后，点「更新抖音登录」。"
        guard let chromeApp else {
            if !workspace.open(url) { loginFeedback = "无法打开浏览器，请手动打开网站登录。" }
            return
        }
        workspace.open([url], withApplicationAt: chromeApp, configuration: .init()) { [weak self] _, error in
            if error != nil {
                DispatchQueue.main.async { self?.loginFeedback = "无法打开 Chrome，请手动打开网站登录。" }
            }
        }
    }

    // 仅在用户点击时调用已有登录检查。打开设置和切回应用都不触发读取。
    func refreshLogin(_ site: LoginSite) {
        guard !busy, !refreshing, !closing else { return }
        if site == .tiktok {
            guard useBrowserLogin || !cookieFile.isEmpty else {
                loginFeedback = "请先开启浏览器登录或导入 Cookie 文件。"; return
            }
            if !cookieFile.isEmpty && !FileManager.default.isReadableFile(atPath: cookieFile) {
                loginFeedback = "无法读取已导入的文件，请重新导入或移除。"; return
            }
        }
        loginProgress = site == .tiktok ? "正在检查 TikTok 登录…" : "正在更新抖音登录…"
        loginFeedback = ""
        refreshing = launch(["mode": site == .tiktok ? "refresh_tiktok" : "refresh"])
        if !refreshing { loginFeedback = message }
    }
    func shutdown() {
        closing = true
        if let observer = activeObserver {
            NotificationCenter.default.removeObserver(observer)
            activeObserver = nil
        }
        persist()
        for id in downloads.keys { stopDownload(id) }
        for task in resolvers.values where task.isRunning { task.terminate() }
    }
    private func stopDownload(_ id: UUID) {
        if let task = downloads[id]?.task, task.isRunning { task.terminate() }
    }
    private func environment() -> [String: String] {
        var value = ProcessInfo.processInfo.environment
        value["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"; value["PYTHONDONTWRITEBYTECODE"] = "1"
        if bundledPython != nil, let bin = runtimeBin {
            // 发布包只使用随包的解释器和依赖，避免加载其他 Python 环境的模块。
            value["PYTHONHOME"] = nil
            value["PYTHONPATH"] = nil
            value["PYTHONNOUSERSITE"] = "1"
            value["PATH"] = bin.path + ":" + (value["PATH"] ?? "")
            value["SHIYING_TOOLS"] = bin.path
            value["SHIYING_TIKTOK"] = bin.appendingPathComponent("tiktok_crawler").path
            if value["SSL_CERT_FILE"] == nil {
                value["SSL_CERT_FILE"] = Bundle.main.resourceURL?.appendingPathComponent("vendor/certifi/cacert.pem").path
            }
        }
        if isPreview { value["SHIYING_SUPPORT"] = support.path }
        if !cookieFile.isEmpty && FileManager.default.isReadableFile(atPath: cookieFile) {
            value["SHIYING_COOKIE_FILE"] = cookieFile
        }
        return value
    }
    private func launch(_ request: [String: Any], row: DownloadRow? = nil) -> Bool {
        let payload = Self.withSiteSession(request, cookieFile: cookieFile, row: row)
        guard let runner = Bundle.main.url(forResource: "Runner", withExtension: "py"),
              let bytes = try? JSONSerialization.data(withJSONObject: payload),
              FileManager.default.isExecutableFile(atPath: python) else {
            message = "未找到本机下载组件，请重新安装黑喵下崽。"; isError = true; return false
        }
        let download = DownloadProcess(row: row, seriesTitle: payload["series_title"] as? String)
        let task = download.task, input = Pipe(), outputPipe = Pipe()
        task.executableURL = URL(fileURLWithPath: python); task.arguments = ["-u", runner.path]
        task.standardInput = input; task.standardOutput = outputPipe; task.standardError = FileHandle.nullDevice; task.environment = environment()
        do {
            try task.run()
            try input.fileHandleForWriting.write(contentsOf: bytes + Data([10])); try input.fileHandleForWriting.close()
        } catch {
            if task.isRunning { task.terminate() }
            if let index = rows.firstIndex(where: { $0.id == download.id }) {
                rows[index].failed = true; rows[index].finished = true; rows[index].state = "无法启动下载组件"
            }
            isError = true; message = "无法启动下载组件。"; persist()
            return false
        }
        downloads[download.id] = download
        busy = true; isError = false
        if let index = rows.firstIndex(where: { $0.id == download.id }) {
            rows[index].active = true; rows[index].state = "正在获取视频信息…"; persist()
        }
        // 同一子进程的事件先于退出回调进入主线程，独立更新各自的下载行。
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let lines = LineReader { [weak self] data in
                DispatchQueue.main.async { self?.event(data, id: download.id) }
            }
            let handle = outputPipe.fileHandleForReading
            while case let data = handle.availableData, !data.isEmpty { lines.append(data) }
            task.waitUntilExit()
            DispatchQueue.main.async { [weak self] in self?.finishDownload(download.id) }
        }
        return true
    }

    private func finishDownload(_ id: UUID) {
        downloads.removeValue(forKey: id)
        guard !closing else { return }
        busy = !downloads.isEmpty
        if refreshing {
            refreshing = false
            if loginFeedback.isEmpty { loginFeedback = "登录检查未完成，请重试。" }
        }
        if let index = rows.firstIndex(where: { $0.id == id }) {
            rows[index].active = false
            if !rows[index].finished {
                rows[index].finished = true; rows[index].failed = true; rows[index].state = "任务意外结束，可点重试"
            }
        }
        persist(); runNext()
    }

    private func applyResult(_ result: [String: Any], at index: Int) {
        guard let status = result["status"] as? String,
              !rows[index].cancelled || status == "success" else { return }
        rows[index].finished = true
        rows[index].cancelled = status == "cancelled"
        rows[index].failed = status != "success" && !rows[index].cancelled
        let reused = result["reused"] as? Bool == true
        rows[index].state = status == "success" ? (reused ? "已复用本地文件" : "下载完成") : rows[index].cancelled ? "已停止" : result["error"] as? String ?? "下载失败，可重试"
        if rows[index].failed && result["error_code"] as? String == "rate_limited" {
            paused = true
            message = "片源限流，队列已暂停。"
            isError = true
        }
        if let value = result["files"], let encoded = try? JSONSerialization.data(withJSONObject: value), let files = try? JSONDecoder().decode([MediaFile].self, from: encoded) {
            rows[index].files = files
            for file in files { recents.removeAll { $0.file.path == file.path }; recents.insert(RecentFile(file: file, platform: rows[index].platform, date: Date()), at: 0) }
            recents = Array(recents.prefix(300))
        }
    }

    private func event(_ bytes: Data, id: UUID) {
        guard !closing, downloads[id] != nil,
              let data = try? JSONSerialization.jsonObject(with: bytes) as? [String: Any], let kind = data["event"] as? String else { return }
        guard let index = rows.firstIndex(where: { $0.id == id }) else {
            if refreshing && ["refreshed", "cancelled", "error"].contains(kind) {
                loginFeedback = data["message"] as? String ?? "登录检查未完成，请重试。"
                isError = kind == "error"
                message = loginFeedback
            }
            return
        }
        if rows[index].finished && kind != "result" { return }
        switch kind {
        case "prepared":
            if let links = data["links"] as? [[String: String]], let first = links.first { rows[index].platform = first["platform"] ?? rows[index].platform }
        case "started", "refreshing":
            rows[index].state = kind == "refreshing" ? "正在更新抖音登录…" : "正在获取视频信息…"
        case "stage": rows[index].state = data["message"] as? String ?? "正在处理…"
        case "progress":
            let amount = (data["downloaded"] as? NSNumber)?.int64Value ?? 0
            rows[index].received = amount
            var detail = "正在下载 · " + ByteCountFormatter.string(fromByteCount: amount, countStyle: .file)
            if let speed = (data["speed"] as? NSNumber)?.int64Value, speed > 0 { detail += " · " + ByteCountFormatter.string(fromByteCount: speed, countStyle: .file) + "/秒" }
            rows[index].state = detail
        case "result":
            guard let result = data["result"] as? [String: Any] else { return }
            applyResult(result, at: index)
            persist()
        case "cancelled", "error":
            rows[index].finished = true
            rows[index].failed = kind == "error"; rows[index].cancelled = kind == "cancelled"
            rows[index].state = kind == "cancelled" ? "已停止" : data["message"] as? String ?? "下载未完成"
            persist()
        default: break
        }
    }
}
