// macOS on-device image classifier. see <img>... -> one JSON line per image: top labels + confidence.
import Foundation
import Vision
for a in CommandLine.arguments.dropFirst() {
    let r = VNClassifyImageRequest()
    do {
        try VNImageRequestHandler(url: URL(fileURLWithPath: a), options: [:]).perform([r])
        let o = (r.results ?? []).prefix(12).map { ["label": $0.identifier, "p": Double($0.confidence)] as [String: Any] }
        let j = try JSONSerialization.data(withJSONObject: ["file": a, "top": o])
        print(String(data: j, encoding: .utf8)!)
    } catch { print("{\"file\":\"\(a)\",\"error\":\"\(error)\"}") }
}
