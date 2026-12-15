import SwiftUI
import AppKit
import UniformTypeIdentifiers

private enum ToolSheet: String, Identifiable { case add, history, settings; var id: String { rawValue } }

struct ContentView: View {
    @StateObject var model = DownloadModel()
    @State private var sheet: ToolSheet?
    @State private var targeted = false
    @State private var searchOpen = false
    @State private var query = ""
    @State private var selection = Set<UUID>()
    @State private var openedSeries: String?
    private let accent = Color(red: 0.58, green: 0.42, blue: 0.80)
    var body: some View {
        VStack(spacing: 0) {
            if searchOpen && openedSeries == nil {
                HStack(spacing: 9) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("搜索下载任务", text: $query).textFieldStyle(.plain)
                    Button { query = ""; searchOpen = false } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }.buttonStyle(.plain)
                }.padding(.horizontal, 20).padding(.vertical, 12)
                Divider()
            }
            ZStack {
                Color(nsColor: .windowBackgroundColor)
                if let key = openedSeries {
                    seriesDetail(key)
                } else if model.rows.isEmpty {
                    VStack(spacing: 18) {
                        Image(systemName: "arrow.down.to.square").font(.system(size: 78, weight: .ultraLight)).foregroundStyle(.tertiary)
                        VStack(spacing: 9) {
                            Text(targeted ? "松开以添加下载" : "把视频链接拖到这里").font(.system(size: 21, weight: .medium))
                            Text("也可以粘贴链接，或点左下角的 ＋ 添加多个任务")
                                .font(.system(size: 13)).foregroundStyle(.secondary)
                        }
                        Text("小红书 · 红果 · 抖音 · TikTok / 短剧 · 快手 · B站 · YouTube")
                            .font(.system(size: 12)).foregroundStyle(.secondary).padding(.top, 2)
                    }.padding(30)
                } else {
                    queueList
                }
                if targeted { RoundedRectangle(cornerRadius: 10).strokeBorder(accent, style: StrokeStyle(lineWidth: 2, dash: [7, 5])).padding(10).allowsHitTesting(false) }
            }
            Divider()
            HStack(spacing: 17) {
                tool("plus", "添加链接", shortcut: "n") { sheet = .add }
                tool("doc.on.clipboard", "粘贴链接并下载", shortcut: "v") { model.paste() }
                tool(model.paused ? "play.circle" : "pause.circle", model.paused ? "继续队列" : "当前下载完成后暂停队列") { model.toggleQueue() }
                    .disabled(!model.busy && !model.rows.contains { !$0.finished })
                if model.rows.contains(where: { $0.failed && !$0.active && $0.groupKey != nil }) {
                    tool("arrow.clockwise.circle", "重试失败分集或合集作品") { model.retryFailedEpisodes() }
                }
                Spacer(minLength: 10)
                if model.busy || model.resolving > 0 { ProgressView().controlSize(.mini) }
                Text(model.status).font(.system(size: 12)).foregroundStyle(model.isError ? Color.red : Color.secondary)
                    .lineLimit(1).truncationMode(.middle).accessibilityLabel("任务状态：\(model.status)")
                Spacer(minLength: 10)
                tool("folder", "打开统一下载目录：\(model.output)") { model.openFolder() }
                tool("magnifyingglass", "搜索下载任务") { searchOpen.toggle(); if !searchOpen { query = "" } }
                    .disabled(openedSeries != nil)
                tool("xmark.circle", "清空已完成任务（保留文件）") { model.clearCompleted() }
                    .disabled(!model.rows.contains { $0.finished && !$0.active })
                tool("clock", "下载历史") { sheet = .history }
                tool("gearshape", "下载设置") { sheet = .settings }
            }.buttonStyle(.plain).font(.system(size: 18, weight: .regular)).foregroundStyle(accent)
             .padding(.horizontal, 18).frame(height: 46).background(Color(nsColor: .controlBackgroundColor))
        }
        .frame(minWidth: 760, idealWidth: 900, minHeight: 480, idealHeight: 620)
        .tint(accent)
        .onDrop(of: [UTType.url.identifier, UTType.plainText.identifier], isTargeted: $targeted, perform: dropped)
        .onPasteCommand(of: [UTType.url, UTType.plainText]) { providers in _ = dropped(providers) }
        .sheet(item: $sheet) { kind in
            switch kind {
            case .add: AddLinksView(model: model)
            case .history: DownloadHistoryView(model: model)
            case .settings: DownloadSettingsView(model: model)
            }
        }
        .onAppear { model.runNext() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in model.shutdown() }
        .onReceive(NotificationCenter.default.publisher(for: .shiyingAdd)) { _ in sheet = .add }
        .onReceive(NotificationCenter.default.publisher(for: .shiyingPaste)) { _ in if sheet == nil { model.paste() } }
        .onReceive(NotificationCenter.default.publisher(for: .shiyingSettings)) { _ in sheet = .settings }
    }

    @ViewBuilder private var queueList: some View {
        let entries = DownloadListEntry.grouped(model.rows, matching: query)
        if entries.isEmpty {
            ContentUnavailableView.search(text: query)
        } else {
            List(selection: $selection) {
                ForEach(entries) { entry in
                    switch entry {
                    case let .task(row):
                        DownloadTaskView(row: row, model: model, accent: accent)
                            .tag(row.id).listRowInsets(taskInsets)
                    case let .series(key, series):
                        Button {
                            selection.removeAll()
                            openedSeries = key
                        } label: {
                            HStack(spacing: 16) {
                                Image(systemName: "folder.fill")
                                    .font(.system(size: 24)).foregroundStyle(accent)
                                    .frame(width: 48, height: 40)
                                    .background(.quaternary, in: RoundedRectangle(cornerRadius: 7))
                                    .accessibilityHidden(true)
                                VStack(alignment: .leading, spacing: 5) {
                                    Text(series.title).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                                    Text("\(series.episodes.count) \(series.unit) · \(series.status)")
                                        .font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1)
                                }
                                Spacer()
                                Image(systemName: "chevron.right")
                                    .font(.system(size: 12, weight: .medium)).foregroundStyle(.secondary)
                                    .accessibilityHidden(true)
                            }.padding(.vertical, 10).contentShape(Rectangle())
                        }.buttonStyle(.plain).listRowInsets(taskInsets)
                    }
                }
            }.listStyle(.plain).scrollContentBackground(.hidden)
             .onDeleteCommand { for id in selection { model.remove(id) }; selection.removeAll() }
        }
    }

    private func seriesDetail(_ key: String) -> some View {
        let series = DownloadSeries(episodes: model.rows.filter { $0.groupKey == key })
        let episodes = series.orderedEpisodes
        return VStack(spacing: 0) {
            HStack(spacing: 14) {
                Button { selection.removeAll(); openedSeries = nil } label: {
                    Label("返回下载列表", systemImage: "chevron.left")
                }
                Text(series.title).font(.system(size: 15, weight: .semibold)).lineLimit(1)
                Spacer()
                Text("\(episodes.count) \(series.unit)").font(.system(size: 12)).foregroundStyle(.secondary)
            }.padding(.horizontal, 20).padding(.vertical, 12)
            Divider()
            if episodes.isEmpty {
                ContentUnavailableView("没有分集任务", systemImage: "folder")
            } else {
                List(episodes, selection: $selection) { row in
                    DownloadTaskView(row: row, model: model, accent: accent, showEpisodeNumber: true)
                        .tag(row.id).listRowInsets(taskInsets)
                }.listStyle(.plain).scrollContentBackground(.hidden)
                 .onDeleteCommand { for id in selection { model.remove(id) }; selection.removeAll() }
            }
        }
    }

    private let taskInsets = EdgeInsets(top: 0, leading: 20, bottom: 0, trailing: 18)

    private func tool(_ symbol: String, _ label: String, shortcut: KeyEquivalent? = nil, action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: symbol).frame(width: 23, height: 28).contentShape(Rectangle()) }
            .help(label).accessibilityLabel(label)
    }
    private func dropped(_ providers: [NSItemProvider]) -> Bool {
        let group = DispatchGroup(), lock = NSLock()
        var values: [String] = []
        for provider in providers {
            let type = provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) ? UTType.url.identifier : UTType.plainText.identifier
            group.enter()
            provider.loadItem(forTypeIdentifier: type, options: nil) { item, _ in
                let value: String?
                if let url = item as? URL { value = url.absoluteString }
                else if let text = item as? String { value = text }
                else if let data = item as? Data { value = String(data: data, encoding: .utf8) }
                else { value = nil }
                if let value = value { lock.lock(); values.append(value); lock.unlock() }
                group.leave()
            }
        }
        group.notify(queue: .main) { model.enqueue(values.joined(separator: "\n")) }
        return !providers.isEmpty
    }
}

private struct DownloadTaskView: View {
    let row: DownloadRow
    @ObservedObject var model: DownloadModel
    let accent: Color
    var showEpisodeNumber = false
    private var title: String {
        if showEpisodeNumber, let number = row.episodeNumber {
            if row.collectionKey != nil { return row.files.isEmpty ? "作品 \(number)" : row.title }
            return "第 \(number) 集"
        }
        return row.title
    }
    var body: some View {
        HStack(alignment: .center, spacing: 16) {
            VideoPreview(file: row.files.first).frame(width: 108, height: 66)
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 8) {
                    Text(title).font(.system(size: 13, weight: .semibold)).lineLimit(1).truncationMode(.middle)
                    if row.finished && !row.failed && !row.cancelled { Image(systemName: "checkmark.circle.fill").foregroundStyle(.green).font(.system(size: 12)) }
                    Spacer(minLength: 4)
                    Text(row.platform).font(.system(size: 11)).foregroundStyle(.secondary)
                }
                Text(row.url).font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle).textSelection(.enabled)
                if row.active { ProgressView().progressViewStyle(.linear).tint(accent).frame(maxWidth: 470) }
                Text(row.files.isEmpty || row.failed || row.state == "已复用本地文件" ? row.state : row.files.count > 1 ? "已保存 \(row.files.count) 个文件 · " + (row.files.first?.detail ?? "") : row.files.first?.detail ?? row.state)
                    .font(.system(size: 11)).foregroundStyle(row.failed ? Color.red : Color.secondary).lineLimit(2)
            }
            HStack(spacing: 12) {
                if let file = row.files.first {
                    Button { model.play(file) } label: { Image(systemName: "play.circle") }.help("播放视频").accessibilityLabel("播放视频")
                    Button { model.reveal(file) } label: { Image(systemName: "folder") }.help("在访达显示文件").accessibilityLabel("显示文件")
                }
                if row.active || !row.finished {
                    Button { model.cancel(row.id) } label: { Image(systemName: "xmark.circle") }.help("停止此任务").accessibilityLabel("停止此任务")
                } else if row.failed || row.cancelled {
                    if row.failed && row.platform.contains("TikTok") && row.state.contains("会话") {
                        Button("在浏览器打开") { model.openTikTokInBrowser(targetURL: row.url) }
                            .buttonStyle(.bordered)
                            .controlSize(.small)
                            .font(.system(size: 11))
                    }
                    Button { model.retry(row.id) } label: { Image(systemName: "arrow.clockwise.circle") }.help("重试下载").accessibilityLabel("重试下载")
                }
                Menu {
                    if row.failed && row.platform.contains("TikTok") {
                        Button("在默认浏览器打开此集") { model.openTikTokInBrowser(targetURL: row.url) }
                    }
                    if row.failed || row.cancelled { Button("重试下载") { model.retry(row.id) } }
                    Button("复制来源链接") { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(row.url, forType: .string) }
                    Button("从列表移除（保留文件）") { model.remove(row.id) }
                } label: { Image(systemName: "ellipsis.circle") }.menuStyle(.borderlessButton).fixedSize()
            }.font(.system(size: 17)).foregroundStyle(accent).buttonStyle(.borderless)
        }.padding(.vertical, 15).contentShape(Rectangle())
    }
}

private struct VideoPreview: View {
    let file: MediaFile?
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 6).fill(Color(nsColor: .controlBackgroundColor))
            if let thumbnail = file?.thumbnail, let image = NSImage(contentsOfFile: thumbnail) {
                Image(nsImage: image).resizable().scaledToFit()
            } else { Image(systemName: "play.rectangle").font(.system(size: 30, weight: .light)).foregroundStyle(.tertiary) }
        }.clipShape(RoundedRectangle(cornerRadius: 6))
    }
}

private struct AddLinksView: View {
    private enum Mode { case links, hongguo, tiktok, collection }

    private struct SeriesLookup: Equatable {
        let text: String
        let attempt: Int
    }

    private struct TitleSearch: Equatable {
        let query: String
        let id = UUID()
    }

    @ObservedObject var model: DownloadModel
    @Environment(\.dismiss) private var dismiss
    @Environment(\.openURL) private var openURL
    @State private var text = ""
    @State private var mode = Mode.links
    @State private var series = ""
    @State private var episode = "1"
    @State private var allEpisodes = false
    @State private var tiktokText = ""
    @State private var netShortRange = ""
    @State private var lookupAttempt = 0
    @State private var lookupResult: (request: SeriesLookup, series: TikTokSeries)?
    @State private var lookupError: (request: SeriesLookup, message: String)?
    @State private var collectionText = ""
    @State private var collectionAttempt = 0
    @State private var collectionResult: (request: SeriesLookup, value: VideoCollection)?
    @State private var collectionError: (request: SeriesLookup, message: String)?
    @State private var searchText = ""
    @State private var titleSearch: TitleSearch?
    @State private var searchResult: TikTokTitleSearchResult?
    @State private var searchError: String?
    @FocusState private var tiktokFocused: Bool
    @FocusState private var collectionFocused: Bool

    private var lookup: SeriesLookup {
        SeriesLookup(text: tiktokText.trimmingCharacters(in: .whitespacesAndNewlines), attempt: lookupAttempt)
    }

    private var tiktokSeries: TikTokSeries? {
        lookupResult?.request == lookup ? lookupResult?.series : nil
    }

    private var collectionLookup: SeriesLookup {
        SeriesLookup(text: collectionText.trimmingCharacters(in: .whitespacesAndNewlines), attempt: collectionAttempt)
    }

    private var videoCollection: VideoCollection? {
        collectionResult?.request == collectionLookup ? collectionResult?.value : nil
    }

    private var source: String? {
        switch mode {
        case .links:
            return text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : text
        case .hongguo:
            guard series.range(of: "^\\d{6,30}$", options: .regularExpression) != nil,
                  allEpisodes || Int(episode).map({ (1...9999).contains($0) }) == true else { return nil }
            return "hongguo://series/\(series)" + (allEpisodes ? "" : "?episode=\(episode)")
        case .tiktok:
            return tiktokSeries?.selectedLinks(netShortRange)?.joined(separator: "\n")
        case .collection:
            return videoCollection?.links.joined(separator: "\n")
        }
    }

    private var submitLabel: String {
        if mode == .collection {
            guard let collection = videoCollection else { return "下载合集" }
            return "\(model.paused ? "加入" : "下载") \(collection.links.count) 个作品"
        }
        if mode == .tiktok {
            guard let series = tiktokSeries else { return "下载分集" }
            guard let count = series.selectedLinks(netShortRange)?.count else { return "请检查集数" }
            return model.paused ? "加入 \(count) 集" : "下载 \(count) 集"
        }
        return model.paused ? "加入队列" : "添加并下载"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text("添加下载").font(.system(size: 21, weight: .semibold))
            Picker("添加方式", selection: $mode) {
                Text("视频链接").tag(Mode.links)
                Text("短剧整剧").tag(Mode.tiktok)
                Text("作品合集").tag(Mode.collection)
                Text("红果剧集编号").tag(Mode.hongguo)
            }.pickerStyle(.segmented)
            switch mode {
            case .collection:
                collectionFields
            case .hongguo:
                TextField("红果剧集编号", text: $series).textFieldStyle(.roundedBorder)
                HStack { Text("下载第"); TextField("集号", text: $episode).frame(width: 62).textFieldStyle(.roundedBorder).disabled(allEpisodes); Text("集"); Spacer(); Toggle("全部剧集", isOn: $allEpisodes) }
                Text("输入红果剧集编号，再选择需要的单集或全部剧集。")
                    .font(.system(size: 12)).foregroundStyle(.secondary)
            case .tiktok:
                let request = lookup
                tiktokTitleSearch
                Text("粘贴 NetShort、TikTok 任意一集的链接，或 DramaGo 剧集页链接。")
                    .font(.system(size: 12)).foregroundStyle(.secondary)
                HStack {
                    TextField("NetShort、TikTok 或 DramaGo 短剧链接", text: $tiktokText)
                        .textFieldStyle(.roundedBorder).focused($tiktokFocused)
                        .accessibilityLabel("NetShort、TikTok 或 DramaGo 短剧链接")
                        .onChange(of: tiktokText) { netShortRange = "" }
                    Button("粘贴") { tiktokText = NSPasteboard.general.string(forType: .string) ?? "" }
                }
                Group {
                    if let series = tiktokSeries {
                        Text("\(series.title) · 共 \(series.total) 集").fontWeight(.medium)
                        if series.source == "NetShort" {
                            Text("官网开放 \(series.official_count ?? 0) 集，缺少视频时尝试第三方片源 DramaFren。")
                                .foregroundStyle(.secondary)
                            HStack {
                                Text("下载集数")
                                TextField("留空下载整剧，或输入 14、14-35", text: $netShortRange)
                                    .textFieldStyle(.roundedBorder).accessibilityLabel("NetShort 下载集数")
                                if series.selectedLinks(netShortRange) == nil {
                                    Text("请输入 1 到 \(series.total) 之间的集数").foregroundStyle(.red)
                                }
                            }
                        } else if let source = series.source {
                            Text("\(source) 公开片源 · 可下载 \(series.links.count) 集").foregroundStyle(.secondary)
                        }
                    } else if let error = lookupError, error.request == request {
                        HStack {
                            Text(error.message).foregroundStyle(.red)
                            Spacer()
                            Button("重试") { lookupAttempt += 1 }
                        }
                    } else if !request.text.isEmpty {
                        HStack(spacing: 8) {
                            ProgressView().controlSize(.small)
                            Text("正在识别剧集…").foregroundStyle(.secondary)
                        }
                    }
                }.font(.system(size: 12))
                 .task(id: request) { await identifySeries(request) }
                 .onAppear { tiktokFocused = true }
            case .links:
                Text("粘贴作品网址或完整分享文本，多条链接可以一起添加。")
                    .font(.system(size: 12)).foregroundStyle(.secondary)
                TextEditor(text: $text).font(.system(size: 13)).scrollContentBackground(.hidden)
                    .padding(8).frame(height: 130).background(Color(nsColor: .textBackgroundColor), in: RoundedRectangle(cornerRadius: 8))
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.primary.opacity(0.15)))
                    .accessibilityLabel("视频链接或分享文本")
                HStack { Text("支持小红书、红果、TikTok / 短剧、抖音、快手、B站和 YouTube").font(.system(size: 11)).foregroundStyle(.secondary); Spacer(); Button("粘贴") { text = NSPasteboard.general.string(forType: .string) ?? "" } }
            }
            HStack {
                Button("取消") { dismiss() }.keyboardShortcut(.cancelAction)
                Spacer()
                if mode == .tiktok, let series = tiktokSeries, let first = series.selectedLinks(netShortRange)?.first {
                    Button("试下一集") { model.enqueue(first, seriesTitle: series.title); dismiss() }
                        .help("添加所选范围的第一集，验证片源后再批量下载")
                }
                Button(submitLabel) {
                    guard let source else { return }
                    if mode == .collection, let videoCollection {
                        model.enqueueCollection(videoCollection)
                    } else {
                        model.enqueue(source, seriesTitle: mode == .tiktok ? tiktokSeries?.title : nil)
                    }
                    dismiss()
                }.buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction).disabled(source == nil)
            }
        }.padding(26).frame(width: 540)
    }

    private var collectionFields: some View {
        let request = collectionLookup
        return VStack(alignment: .leading, spacing: 12) {
            Text("粘贴抖音或 TikTok 合集里的任意一条作品，也可以粘贴合集页。")
                .font(.system(size: 12)).foregroundStyle(.secondary)
            HStack {
                TextField("作品链接或合集页链接", text: $collectionText)
                    .textFieldStyle(.roundedBorder).focused($collectionFocused)
                Button("粘贴") { collectionText = NSPasteboard.general.string(forType: .string) ?? "" }
            }
            if let collection = videoCollection {
                Text("\(collection.title) · \(collection.links.count) 个作品").fontWeight(.medium)
            } else if let error = collectionError, error.request == request {
                HStack {
                    Text(error.message).foregroundStyle(.red)
                    Spacer()
                    Button("重试") { collectionAttempt += 1 }
                }
            } else if !request.text.isEmpty {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("正在识别合集…").foregroundStyle(.secondary)
                }
            }
        }.font(.system(size: 12))
            .onAppear { collectionFocused = true }
            .task(id: request) {
                guard !request.text.isEmpty, collectionResult?.request != request, collectionError?.request != request else { return }
                do {
                    try await Task.sleep(for: .milliseconds(450))
                    let collection = try await model.lookupCollection(request.text)
                    guard !Task.isCancelled, collectionLookup == request else { return }
                    collectionResult = (request, collection)
                } catch {
                    guard !Task.isCancelled, collectionLookup == request else { return }
                    collectionError = (request, error.localizedDescription)
                }
            }
    }

    private var tiktokTitleSearch: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                TextField("TikTok 短剧名称或关键词", text: $searchText)
                    .textFieldStyle(.roundedBorder)
                    .accessibilityLabel("TikTok 短剧名称或关键词")
                Button("搜剧名", action: startTitleSearch)
                    .disabled(searchText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ||
                              (titleSearch != nil && searchResult == nil && searchError == nil))
            }
            if let result = searchResult, !result.results.isEmpty {
                ScrollView {
                    VStack(spacing: 4) {
                        ForEach(result.results) { match in
                            Button {
                                resetTitleSearch()
                                tiktokText = match.url
                            } label: {
                                HStack {
                                    Text(match.title).lineLimit(2).multilineTextAlignment(.leading)
                                    Spacer()
                                    VStack(alignment: .trailing) {
                                        Text(match.total.map { "目录 \($0) 集" } ?? (match.local ? "本机记录" : "在线目录"))
                                        if result.results.filter({ $0.title == match.title }).count > 1 { Text(match.id) }
                                    }.font(.system(size: 11)).foregroundStyle(.secondary)
                                }.frame(maxWidth: .infinity, alignment: .leading)
                            }.buttonStyle(.bordered)
                        }
                    }.padding(.trailing, 4)
                }.frame(height: min(CGFloat(result.results.count) * 40, 160))
                if let notice = result.notice {
                    Text(notice).font(.system(size: 11)).foregroundStyle(.secondary)
                }
            } else if let message = searchError ?? searchResult.map({ $0.notice ?? "没有找到匹配的 TikTok 短剧，可换个剧名或关键词。" }) {
                HStack {
                    Text(message).foregroundStyle(.secondary)
                    Spacer()
                    Button("在 TikTok 搜索", action: openTikTokSearch)
                }.font(.system(size: 12))
            } else if titleSearch != nil {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("正在搜索短剧…").font(.system(size: 12)).foregroundStyle(.secondary)
                }
            }
        }
        .onChange(of: searchText) { _, _ in resetTitleSearch() }
        .task(id: titleSearch) {
            guard let job = titleSearch, searchResult == nil, searchError == nil else { return }
            do {
                let result = try await model.searchTikTokSeries(job.query)
                guard !Task.isCancelled, titleSearch == job else { return }
                searchResult = result
            } catch {
                guard !Task.isCancelled, titleSearch == job else { return }
                searchError = error.localizedDescription
            }
        }
    }

    private func resetTitleSearch() {
        titleSearch = nil
        searchResult = nil
        searchError = nil
    }

    private func startTitleSearch() {
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return }
        resetTitleSearch()
        tiktokText = ""
        lookupResult = nil
        lookupError = nil
        titleSearch = TitleSearch(query: query)
    }

    private func openTikTokSearch() {
        var address = URLComponents()
        address.scheme = "https"
        address.host = "www.tiktok.com"
        address.path = "/search"
        address.queryItems = [URLQueryItem(name: "q", value: searchText)]
        if let url = address.url { openURL(url) }
    }

    private func identifySeries(_ request: SeriesLookup) async {
        guard !request.text.isEmpty, lookupResult?.request != request, lookupError?.request != request else { return }
        do {
            try await Task.sleep(for: .milliseconds(400))
            let series = try await model.lookupTikTokSeries(request.text)
            guard !Task.isCancelled, lookup == request else { return }
            lookupResult = (request, series)
        } catch {
            guard !Task.isCancelled, lookup == request else { return }
            lookupError = (request, error.localizedDescription)
        }
    }
}

private struct DownloadHistoryView: View {
    @ObservedObject var model: DownloadModel
    @Environment(\.dismiss) private var dismiss
    @State private var query = ""
    private var records: [RecentFile] { query.isEmpty ? model.recents : model.recents.filter { ($0.file.name + $0.platform).localizedCaseInsensitiveContains(query) } }
    var body: some View {
        VStack(spacing: 0) {
            HStack { Text("下载历史").font(.system(size: 20, weight: .semibold)); Spacer(); Button("完成") { dismiss() }.keyboardShortcut(.cancelAction) }.padding(22)
            TextField("搜索历史文件", text: $query).textFieldStyle(.roundedBorder).padding(.horizontal, 22).padding(.bottom, 16)
            Divider()
            if records.isEmpty { ContentUnavailableView("没有下载记录", systemImage: "clock", description: Text("已保存的视频会在这里显示。")) }
            else {
                List(records) { record in
                    HStack(spacing: 12) {
                        VideoPreview(file: record.file).frame(width: 84, height: 52)
                        VStack(alignment: .leading, spacing: 5) {
                            Text(record.file.name).font(.system(size: 12, weight: .medium)).lineLimit(2)
                            Text(record.platform + " · " + record.file.detail).font(.system(size: 11)).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Text(record.date, style: .date).font(.system(size: 10)).foregroundStyle(.secondary)
                        Button { model.play(record.file) } label: { Image(systemName: "play.circle") }.help("播放")
                        Button { model.reveal(record.file) } label: { Image(systemName: "folder") }.help("显示文件")
                    }.buttonStyle(.borderless).padding(.vertical, 5)
                }.listStyle(.plain)
            }
        }.frame(width: 720, height: 500).onAppear { model.reloadHistory() }
    }
}

private struct DownloadSettingsView: View {
    @ObservedObject var model: DownloadModel
    private var loginHint: String {
        if !model.cookieFile.isEmpty { return "TikTok 优先使用导入的 Cookie 文件。移除文件后可改用浏览器登录。" }
        if !model.useBrowserLogin { return "已关闭浏览器登录。开启后可检查 TikTok 登录，或在下方导入文件。" }
        if model.chromeApp == nil { return "未找到 Chrome。更新抖音登录需要 Chrome，TikTok 也可导入 Cookie 文件。" }
        return "在 Chrome 登录后回来检查或更新。抖音使用默认个人资料，首次访问请按系统提示授权。"
    }
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack(spacing: 10) {
                Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 42, height: 42)
                Text("下载设置").font(.system(size: 21, weight: .semibold))
                Spacer()
                Text("黑喵下崽 " + (Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""))
                    .font(.system(size: 12)).foregroundStyle(.secondary)
            }
            VStack(alignment: .leading, spacing: 10) {
                Text("统一保存位置").font(.system(size: 13, weight: .semibold))
                HStack { Image(systemName: "folder"); Text(model.output).font(.system(size: 12)).lineLimit(2).textSelection(.enabled); Spacer(); Button("更改…") { model.chooseFolder() }.disabled(model.busy) }
                Text("新下载直接放入此文件夹，重名自动编号。历史视频保留原位。")
                    .font(.system(size: 12)).foregroundStyle(.secondary)
            }
            Divider()
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("登录状态").font(.system(size: 13, weight: .semibold))
                    Spacer()
                    Text(model.chromeApp != nil ? "Google Chrome · 无需扩展" : "系统默认浏览器")
                        .font(.system(size: 12)).foregroundStyle(.secondary)
                }
                HStack(spacing: 10) {
                    Button("在浏览器登录 TikTok") { model.openLogin(.tiktok) }
                    Button("在浏览器登录抖音") { model.openLogin(.douyin) }
                }.disabled(model.refreshing)
                Toggle("下载时使用浏览器登录状态", isOn: $model.useBrowserLogin)
                    .onChange(of: model.useBrowserLogin) { _, _ in
                        model.loginFeedback = ""
                        model.savePreferences()
                    }.disabled(model.refreshing)
                HStack(spacing: 10) {
                    Button("检查 TikTok 登录") { model.refreshLogin(.tiktok) }
                        .disabled(!model.useBrowserLogin && model.cookieFile.isEmpty)
                    Button("更新抖音登录") { model.refreshLogin(.douyin) }
                        .disabled(model.chromeApp == nil)
                }.disabled(model.busy)
                HStack(spacing: 6) {
                    if model.refreshing { ProgressView().controlSize(.small) }
                    Text(model.refreshing ? model.status : (model.loginFeedback.isEmpty ? loginHint : model.loginFeedback))
                        .font(.system(size: 12)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                HStack(spacing: 10) {
                    Button("导入 Cookie 文件…") { model.chooseCookieFile() }
                    if !model.cookieFile.isEmpty {
                        Text(URL(fileURLWithPath: model.cookieFile).lastPathComponent)
                            .font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                        Button("移除") { model.clearCookieFile() }.controlSize(.small)
                    } else {
                        Text("备用方式 · Netscape 格式 cookies.txt").font(.system(size: 11)).foregroundStyle(.secondary)
                    }
                }.disabled(model.refreshing).onChange(of: model.cookieFile) { _, _ in model.loginFeedback = "" }
            }
            Divider()
            HStack {
                Button("核对本地 TikTok 分集") { model.checkLocalTikTok() }
                    .disabled(!model.rows.contains { $0.failed && !$0.active && $0.tiktokSeriesID != nil })
                Text("查找已保存的视频，避免重复下载。").font(.system(size: 12)).foregroundStyle(.secondary)
            }
            Text("红果支持分享地址和剧集编号。NetShort、TikTok 支持短剧单集及整剧。")
                .font(.system(size: 12)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack { Button("打开下载目录") { model.openFolder() }; Spacer(); Button("完成") { dismiss() }.keyboardShortcut(.defaultAction) }
        }.padding(26).frame(width: 540)
    }
}

extension Notification.Name {
    static let shiyingAdd = Notification.Name("shiying.add")
    static let shiyingPaste = Notification.Name("shiying.paste")
    static let shiyingSettings = Notification.Name("shiying.settings")
}
