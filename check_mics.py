import pyaudio

p = pyaudio.PyAudio()
print("Checking input devices for mono 16kHz support...\n")
for i in range(p.get_device_count()):
    info = p.get_device_info_by_index(i)
    if info["maxInputChannels"] > 0:
        name = info["name"]
        max_ch = info["maxInputChannels"]
        try:
            p.is_format_supported(16000, input_device=i, input_channels=1, input_format=pyaudio.paInt16)
            print(f"  [{i:2d}] OK   - {name} (max_ch={max_ch})")
        except Exception:
            print(f"  [{i:2d}] FAIL - {name} (max_ch={max_ch})")
p.terminate()
