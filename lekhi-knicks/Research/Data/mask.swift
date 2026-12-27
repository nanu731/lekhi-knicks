// Work only on a short, authorized local excerpt. Specify a verified pre-outcome
// endpoint in seconds and a bottom strip as a fraction of the upright frame.
import Foundation
import AVFoundation

let args = CommandLine.arguments
guard args.count == 5, let end = Double(args[3]), (1...60).contains(end),
      let strip = Double(args[4]), (0.05...0.45).contains(strip),
      args[2].range(of: "^[a-f0-9]{20}\\.mov$", options: .regularExpression) != nil
else { throw CocoaError(.fileWriteInvalidFileName) }

let source = URL(fileURLWithPath: args[1])
let destination = URL(fileURLWithPath: args[2])
let file = FileManager.default
guard try source.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey]).isRegularFile == true,
      !file.fileExists(atPath: destination.path) else { throw CocoaError(.fileWriteFileExists) }
let asset = AVURLAsset(url: source)
let tracks = try await asset.loadTracks(withMediaType: .video)
guard tracks.count == 1, try await asset.load(.duration).seconds >= end,
      try await tracks[0].load(.preferredTransform).isIdentity else {
    throw CocoaError(.fileReadCorruptFile)
}
let size = try await tracks[0].load(.naturalSize)
let width = Int(size.width), height = Int(size.height)
let reader = try AVAssetReader(asset: asset)
let frames = AVAssetReaderTrackOutput(track: tracks[0], outputSettings: [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA
])
reader.add(frames)
let tmp = destination.deletingLastPathComponent().appendingPathComponent(UUID().uuidString + ".mov")
let writer = try AVAssetWriter(url: tmp, fileType: .mov)
let video = AVAssetWriterInput(mediaType: .video, outputSettings: [
    AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: width, AVVideoHeightKey: height
])
writer.add(video)
guard writer.startWriting(), reader.startReading() else { throw CocoaError(.fileReadUnknown) }
writer.startSession(atSourceTime: .zero)
var last = 0.0
while let frame = frames.copyNextSampleBuffer() {
    let time = CMSampleBufferGetPresentationTimeStamp(frame).seconds
    if time >= end { break }
    guard time.isFinite, time >= last, time - last <= 0.2,
          let buffer = CMSampleBufferGetImageBuffer(frame),
          CVPixelBufferGetWidth(buffer) == width, CVPixelBufferGetHeight(buffer) == height,
          CVPixelBufferLockBaseAddress(buffer, []) == kCVReturnSuccess else {
        throw CocoaError(.fileReadCorruptFile)
    }
    last = time
    let stride = CVPixelBufferGetBytesPerRow(buffer)
    let first = Int(Double(height) * (1 - strip))
    memset(CVPixelBufferGetBaseAddress(buffer)!.advanced(by: first * stride), 0, (height - first) * stride)
    CVPixelBufferUnlockBaseAddress(buffer, [])
    while !video.isReadyForMoreMediaData {
        guard writer.status == .writing else { throw CocoaError(.fileWriteUnknown) }
        try await Task.sleep(nanoseconds: 2_000_000)
    }
    guard video.append(frame) else { throw CocoaError(.fileWriteUnknown) }
}
guard last >= end - 0.2, reader.status != .failed else { throw CocoaError(.fileReadCorruptFile) }
writer.endSession(atSourceTime: CMTime(seconds: end, preferredTimescale: 600))
video.markAsFinished()
await writer.finishWriting()
let check = AVURLAsset(url: tmp)
guard writer.status == .completed, try await check.loadTracks(withMediaType: .audio).isEmpty,
      abs(try await check.load(.duration).seconds - end) < 0.05 else { throw CocoaError(.fileWriteUnknown) }
try file.moveItem(at: tmp, to: destination)
print("Muted candidate only. Verify overlay coverage, endpoint and continuity before rating.")
