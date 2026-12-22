// almost: the wider viewer. Reads image paths on stdin (one per line; "full:" prefix = every kind of looking), writes one JSON line each.
import Foundation
import Vision
import ImageIO
setvbuf(stdout, nil, _IOLBF, 0)
func pt(_ p: VNRecognizedPoint) -> [Double] { [Double(p.location.x), 1 - Double(p.location.y), Double(p.confidence)] }
func box(_ b: CGRect) -> [Double] { [Double(b.minX), 1 - Double(b.maxY), Double(b.width), Double(b.height)] }
while let raw = readLine() {
  autoreleasepool {
    let full = raw.hasPrefix("full:"); let path = full ? String(raw.dropFirst(5)) : raw
    var j: [String: Any] = ["file": path]
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil), let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { print("{}"); return }
    let h = VNImageRequestHandler(cgImage: img, options: [:])
    let c = VNClassifyImageRequest()
    try? h.perform([c])
    var top: [String: Double] = [:]
    for o in (c.results ?? []) where o.confidence > 0.0003 { top[o.identifier] = Double(o.confidence) }
    j["top"] = top
    if full {
      let sal = VNGenerateAttentionBasedSaliencyImageRequest(), body = VNDetectHumanBodyPoseRequest(), hand = VNDetectHumanHandPoseRequest()
      let ani = VNDetectAnimalBodyPoseRequest(), face = VNDetectFaceLandmarksRequest(), rect = VNDetectRectanglesRequest(), text = VNRecognizeTextRequest()
      rect.maximumObservations = 12; rect.minimumConfidence = 0.2; rect.minimumSize = 0.05; rect.minimumAspectRatio = 0.1; rect.quadratureTolerance = 40
      hand.maximumHandCount = 4; text.recognitionLevel = .fast
      let hor = VNDetectHorizonRequest()
      for r in [sal, body, hand, ani, face, rect, text, hor] as [VNRequest] { do { try h.perform([r]) } catch { j["err"] = "\(error)" } }
      if let s = sal.results?.first {
        let b = s.pixelBuffer; CVPixelBufferLockBaseAddress(b, .readOnly)
        let w = CVPixelBufferGetWidth(b), hh = CVPixelBufferGetHeight(b), st = CVPixelBufferGetBytesPerRow(b) / 4
        let p = CVPixelBufferGetBaseAddress(b)!.assumingMemoryBound(to: Float.self)
        var a: [Double] = []; for y in 0..<hh { for x in 0..<w { a.append((Double(p[y * st + x]) * 1000).rounded() / 1000) } }
        CVPixelBufferUnlockBaseAddress(b, .readOnly); j["sal"] = a; j["salw"] = w
      }
      j["body"] = (body.results ?? []).map { o in Dictionary(uniqueKeysWithValues: ((try? o.recognizedPoints(.all)) ?? [:]).map { ($0.key.rawValue.rawValue, pt($0.value)) }) }
      j["hand"] = (hand.results ?? []).map { o in Dictionary(uniqueKeysWithValues: ((try? o.recognizedPoints(.all)) ?? [:]).map { ($0.key.rawValue.rawValue, pt($0.value)) }) }
      j["animal"] = (ani.results ?? []).map { o in Dictionary(uniqueKeysWithValues: ((try? o.recognizedPoints(.all)) ?? [:]).map { ($0.key.rawValue.rawValue, pt($0.value)) }) }
      j["face"] = (face.results ?? []).map { box($0.boundingBox) }
      j["rect"] = (rect.results ?? []).map { r in [r.topLeft, r.topRight, r.bottomRight, r.bottomLeft].map { [Double($0.x), 1 - Double($0.y)] } }
      j["text"] = (text.results ?? []).map { ["b": box($0.boundingBox), "s": $0.topCandidates(1).first?.string ?? ""] as [String: Any] }
      if let o = hor.results?.first { j["horizon"] = Double(o.angle) }
    }
    print(String(data: try! JSONSerialization.data(withJSONObject: j), encoding: .utf8)!)
  }
}
