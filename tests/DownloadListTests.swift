import Foundation

@main
struct DownloadListTests {
    static func main() throws {
        let unrelated = DownloadRow(platform: "抖音", url: "https://www.douyin.com/video/42")
        let tenth = episode(10, failed: true)
        let second = episode(2)
        let disabled = ["mode": "download", "use_browser": "false"]
        let imported = "tiktok.txt"
        precondition(DownloadModel.withSiteSession(disabled, cookieFile: imported, row: unrelated)["use_browser"] as? String == "false",
                     "导入 TikTok 文件不能开启抖音的 Chrome 登录同步")
        precondition(DownloadModel.withSiteSession(disabled, cookieFile: imported, row: second)["use_browser"] as? String == "true")
        precondition(DownloadModel.withSiteSession(disabled, cookieFile: "", row: second)["use_browser"] as? String == "false")
        let rows = [unrelated, tenth, second]
        let entries = DownloadListEntry.grouped(rows, matching: "")
        precondition(entries.map(\.id) == [.task(unrelated.id), .series("TikTok-123")])
        guard case let .series(_, series) = entries[1] else { preconditionFailure("Expected a series") }
        precondition(series.orderedEpisodes.map(\.id) == [second.id, tenth.id])
        precondition(series.status == "1 集等待 · 1 集失败")
        precondition(DownloadListEntry.grouped(rows, matching: "剧名").map(\.id) == [.series("TikTok-123")])
        precondition(DownloadListEntry.grouped(rows, matching: "/10").map(\.id) == [.series("TikTok-123")])
        precondition(DownloadListEntry.grouped(rows, matching: "抖音").map(\.id) == [.task(unrelated.id)])
        precondition(DownloadListEntry.grouped([second], matching: "").map(\.id) == [.task(second.id)])
        let netID = "2115297708412678145"
        let links = (1...35).map { "https://netshort.com/episode/x-\(netID)-ep-\($0)" }
        let ns = TikTokSeries(title: "日语版", total: 35, links: links, source: "NetShort", official_count: 13)
        precondition(ns.selectedLinks("") == links)
        precondition(ns.selectedLinks("14-35") == Array(links.suffix(22)))
        precondition(ns.selectedLinks("14") == [links[13]])
        for bad in ["14-36", "14-", "14-13", "0", "-1", "1 2"] {
            precondition(ns.selectedLinks(bad) == nil)
        }
        let nsRows = [35, 2, 14].map { DownloadRow(platform: "NetShort 短剧", url: links[$0 - 1]) }
        let mixed = DownloadListEntry.grouped(rows + nsRows, matching: "")
        precondition(mixed.count == 3)
        guard case let .series(key, nsGroup) = mixed.last else { preconditionFailure("Expected NetShort") }
        precondition(key == "NetShort-" + netID)
        precondition(nsGroup.orderedEpisodes.compactMap(\.episodeNumber) == [2, 14, 35])
        for source in ["DramaBox", "GoodShort", "ShortMax"] {
            let urls = (1...61).map { "https://example.org/episode/\($0 + 1)-\($0 + 99)" }
            let preview = TikTokSeries(title: "测试", total: 61, links: urls, source: source, official_count: 5)
            precondition(preview.selectedLinks("") == urls)
            precondition(preview.selectedLinks("60") == [urls[59]])
            precondition(preview.selectedLinks("60-61") == Array(urls.suffix(2)))
            precondition(preview.selectedLinks("60-62") == nil && preview.selectedLinks("61-60") == nil)
            let key = source + "-31000835255"
            let items = [60, 2].map { DownloadRow(platform: source + " 短剧", url: urls[$0 - 1],
                                                 dramaKey: key, dramaNumber: $0) }
            let saved = try JSONDecoder().decode([DownloadRow].self, from: JSONEncoder().encode(items))
            guard case let .series(id, group) = DownloadListEntry.grouped(saved, matching: "").first else {
                preconditionFailure("缺少整剧分组")
            }
            precondition(id == key && group.orderedEpisodes.compactMap(\.episodeNumber) == [2, 60])
        }
        print("整剧合并、分集顺序和普通任务测试通过")
    }

    private static func episode(_ number: Int, failed: Bool = false) -> DownloadRow {
        DownloadRow(platform: "TikTok短剧", url: "https://www.tiktok.com/shortdrama/episode/123/\(number)",
                    finished: failed, failed: failed, seriesTitle: "示例剧名")
    }
}
