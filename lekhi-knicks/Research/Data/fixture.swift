import AVFoundation
import Foundation
import CoreText
let file=URL(fileURLWithPath:CommandLine.arguments[1])
if CommandLine.arguments.count == 2 {
    let a=AVURLAsset(url:file)
    print(try await a.load(.duration).seconds)
    exit(0)
}
let w=try AVAssetWriter(url:file,fileType:.mov)
let input=AVAssetWriterInput(mediaType:.video,outputSettings:[AVVideoCodecKey:AVVideoCodecType.h264,AVVideoWidthKey:640,AVVideoHeightKey:360])
let pix=AVAssetWriterInputPixelBufferAdaptor(assetWriterInput:input,sourcePixelBufferAttributes:[kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA,kCVPixelBufferWidthKey as String:640,kCVPixelBufferHeightKey as String:360])
w.add(input)
guard w.startWriting() else {print(String(describing:w.error));exit(1)}
w.startSession(atSourceTime:.zero)
for i in 0..<420 {
 while !input.isReadyForMoreMediaData {try await Task.sleep(nanoseconds:2000000)}
 var frame:CVPixelBuffer?
 CVPixelBufferPoolCreatePixelBuffer(nil,pix.pixelBufferPool!,&frame)
 let buf=frame!
 CVPixelBufferLockBaseAddress(buf,[])
 let context=CGContext(data:CVPixelBufferGetBaseAddress(buf),width:640,height:360,bitsPerComponent:8,bytesPerRow:CVPixelBufferGetBytesPerRow(buf),space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.noneSkipFirst.rawValue)!
 context.setFillColor(gray:0.14,alpha:1)
 context.fill(CGRect(x:0,y:0,width:640,height:360))
 let t=i/10
 let string: String
 switch t {
 case 0..<28: string=String(format:"Q2     9:%02d",59-t)
 case 28...29: string="BREAK"
 case 30...37: string=String(format:"OT     4:%02d",50-t)
 default: string="4TH     0:12.5"
 }
 let attrs=[kCTFontAttributeName: CTFontCreateWithName("Helvetica-Bold" as CFString,34,nil), kCTForegroundColorAttributeName: CGColor(gray:1,alpha:1)] as CFDictionary
 context.textPosition=CGPoint(x:t<28 ? 390 : 30,y:30)
 CTLineDraw(CTLineCreateWithAttributedString(CFAttributedStringCreate(nil,string as CFString,attrs)),context)
 CVPixelBufferUnlockBaseAddress(buf,[])
 if !pix.append(buf,withPresentationTime:CMTime(value:Int64(i),timescale:10)){exit(2)}
}
input.markAsFinished()
await w.finishWriting()
print(w.status.rawValue)
