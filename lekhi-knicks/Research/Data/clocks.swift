import Foundation
import AVFoundation
import Vision

// Emit temporary OCR observations on stdout. Never export frames.
let source = AVURLAsset(url: URL(fileURLWithPath: CommandLine.arguments[1]))
let duration = try await source.load(.duration).seconds
guard duration.isFinite, duration > 0 else { throw CocoaError(.fileReadCorruptFile) }
let generator = AVAssetImageGenerator(asset: source)
generator.appliesPreferredTrackTransform = true
generator.requestedTimeToleranceBefore = CMTime(seconds: 0.09, preferredTimescale: 600)
generator.requestedTimeToleranceAfter = generator.requestedTimeToleranceBefore
for second in stride(from: 0.0, to: duration, by: 1.0) {
    let frame = try await generator.image(at: CMTime(seconds: second, preferredTimescale: 600))
    try autoreleasepool {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["en-US"]
        request.regionOfInterest = CGRect(x: 0, y: 0, width: 1, height: 0.30)
        try VNImageRequestHandler(cgImage: frame.image, options: [:]).perform([request])
        let texts = (request.results ?? []).compactMap { observation -> String? in
            guard let best = observation.topCandidates(1).first, best.confidence >= 0.65 else { return nil }
            return best.string
        }
        print("\(frame.actualTime.seconds)\t" + texts.joined(separator: " "))
    }
}
