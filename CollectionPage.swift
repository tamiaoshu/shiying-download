@preconcurrency import WebKit

@MainActor
final class CollectionPage: NSObject, WKNavigationDelegate {
    private let view: WKWebView

    override init() {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        view = WKWebView(frame: CGRect(x: 0, y: 0, width: 900, height: 700), configuration: configuration)
        super.init()
        view.navigationDelegate = self
    }

    func playlist(for video: URL) async throws -> String? {
        let id = video.lastPathComponent
        guard video.scheme == "https", video.host == "www.tiktok.com",
              id.range(of: #"^[0-9]{10,25}$"#, options: .regularExpression) != nil else { return nil }
        view.load(URLRequest(url: video))
        defer { view.stopLoading() }
        for _ in 0..<25 {
            try await Task.sleep(for: .milliseconds(600))
            guard view.url?.host == video.host, view.url?.path == video.path else { continue }
            let value = try? await view.evaluateJavaScript("""
                (() => {
                    const source = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');
                    if (!source) return null;
                    const item = JSON.parse(source.textContent).__DEFAULT_SCOPE__?.['webapp.video-detail']?.itemInfo?.itemStruct;
                    if (!item) return null;
                    return {id: String(item.id), playlist: String(item.playlistId || item.mixInfo?.mixId || '')};
                })()
                """)
            guard let entry = value as? [String: String], entry["id"] == id else { continue }
            return entry["playlist"]
        }
        return nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = navigationAction.request.url
        decisionHandler(url?.scheme == "https" && url?.host == "www.tiktok.com" ? .allow : .cancel)
    }
}
