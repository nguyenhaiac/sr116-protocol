# SR116 smart ring BLE protocol

This repository contains the [reverse-engineered Bluetooth Low Energy protocol](PROTOCOL.md) and Python helpers for reading health data and downloading voice recordings from an SR116 smart ring.

## The story behind this project

I'm a pretty forgetful person, and I've always wanted something that would let me quickly capture my thoughts before they disappear. The Pebble Index caught my attention, but its non-replaceable battery and relatively high price were deal-breakers for me. So, naturally, I went looking for alternatives on Chinese marketplaces.

Last year, I stumbled upon this smart ring on Alibaba. It came with a surprisingly decent set of features:

- Fitness and health tracking
- Offline voice recording
- Live translation via a companion app
- Bluetooth media and gesture controls

The hardware seemed great. The software, however, was... pretty *meh*.

The ring relies on a companion app called **LoraFit**, which is tied to an AI platform based in China. I'm not particularly enthusiastic about sending my personal voice recordings to a cloud service I have little control over. As a result, the ring ended up sitting in a drawer for most of the year.

I had always intended to reverse-engineer the communication protocol and build my own software for it, but, as with many of my other side projects, I never quite found the time.

### Enter AI-assisted reverse engineering

One day, it occurred to me that AI has become surprisingly good at reverse engineering. People have been reverse-engineering similar smart rings for quite some time — just not this specific model, as far as I could tell.

So I connected the ring to my PC, gave an AI coding agent the APK of the official Android application, and asked it to figure out how the two communicate.

After some back and forth, static analysis of the APK, and experimentation with the physical device, we managed to reverse-engineer a significant portion of its BLE protocol, including how to:

- Query device information and battery status
- Retrieve historical health and movement data
- Trigger heart rate and blood oxygen measurements
- Check how many voice recordings are stored on the ring
- Download recordings over Bluetooth
- Decode raw Opus audio into playable WAV files
- Manage the offline recording queue

Once we understood how the ring worked, I also asked the AI to build a standalone Android companion app for it: [Pulse for Android](https://github.com/nguyenhaiac/pulse-sr116-android).

### Taking back control of the hardware

And just like that, I'm finally free from Chinese spyware!

*Just kidding. I have no evidence that the original application is spyware. I simply prefer having control over my own devices and data.*

The idea is simple: tap the ring a few times to record a thought, then sync the recording directly to my phone. Everything can be stored and processed locally, without relying on the manufacturer's cloud infrastructure.

From there, I can build whatever I want on top of it:

- Local speech-to-text transcription using Whisper
- AI-powered note summarization
- Automatic integration with Obsidian or Logseq
- Voice-driven reminders and to-do lists
- Searchable voice notes
- Long-term health and activity tracking

More importantly, **I get to decide where my data goes and what happens to it.**

## Identifying the ring

The SR116 appears to be a white-label product, so you may find it sold under several different brands on Alibaba, AliExpress, and other marketplaces.

| Property | What to look for |
|---|---|
| Model | SR116 |
| Bluetooth device name | `SR116-XXXX` |
| Official companion app | LoraFit |
| Connectivity | Bluetooth Low Energy (BLE) |
| Key feature | Built-in microphone with offline voice recording |

A ring that uses LoraFit is a good starting point, although compatibility isn't guaranteed. The app supports multiple hardware variants.

## Trying it yourself

Start with the [protocol reference](PROTOCOL.md) for packet layouts, tested commands, and Windows examples. The helpers are configured for my ring, so update the Bluetooth address and its numeric equivalent in the connection code before using them with yours.

## Project status

This is an ongoing, AI-assisted reverse-engineering project. The protocol reference distinguishes what we've verified on physical hardware from what we've only found in the app. Live audio streaming, for example, is still experimental.

If you own a similar ring, discover additional commands, or manage to get this working with another hardware variant, contributions and findings are very welcome.

**You bought the hardware. You should be able to decide how to use it.**
