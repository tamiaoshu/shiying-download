import Foundation

@main
struct DownloadListTests {
    static func main() throws {
        let unrelated = DownloadRow(platform: "抖音", url: "https://www.douyin.com/video/42")
        let tenth = episode(10, failed: true)
        let second = episode(2)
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
        print("整剧合并、分集顺序和普通任务测试通过")
    }

    private static func episode(_ number: Int, failed: Bool = false) -> DownloadRow {
        DownloadRow(platform: "TikTok短剧", url: "https://www.tiktok.com/shortdrama/episode/123/\(number)",
                    finished: failed, failed: failed, seriesTitle: "示例剧名")
    }
}
