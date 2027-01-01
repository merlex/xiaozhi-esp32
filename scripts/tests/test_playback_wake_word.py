"""Exercise the real wake-word interruption path with queued downlink audio."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def block(text, marker):
    start = text.index(marker)
    depth = 0
    for i in range(text.index('{', start), len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError(f'Unclosed block: {marker}')


@unittest.skipUnless(shutil.which('c++'), 'requires a host C++ compiler')
class PlaybackWakeWordTests(unittest.TestCase):
    def test_abort_discards_playback_before_listening(self):
        source = (ROOT / 'main/application.cc').read_text(encoding='utf8')
        methods = '\n'.join(block(source, marker) for marker in (
            'void Application::HandleWakeWordDetectedEvent()',
            'void Application::AbortSpeaking(AbortReason reason)',
            'void Application::CancelTts()',
            'void Application::SetListeningMode(ListeningMode mode)',
        ))
        code = r'''
#include <cassert>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
#define ESP_LOGI(...) ((void)0)
enum State { kDeviceStateIdle, kDeviceStateListening, kDeviceStateSpeaking,
             kDeviceStateNotifying, kDeviceStateActivating };
enum ListeningMode { kListeningModeAutoStop, kListeningModeManualStop, kListeningModeRealtime };
enum AbortReason { kAbortReasonWakeWordDetected };
namespace Lang::Sounds { constexpr int OGG_POPUP=0; constexpr int OGG_EXCLAMATION=1; }
struct Protocol {
    int aborts=0, starts=0;
    void SendAbortSpeaking(AbortReason r) { assert(r==kAbortReasonWakeWordDetected); ++aborts; }
    void SendStartListening(ListeningMode) { ++starts; }
};
struct Application {
    std::shared_ptr<Protocol> protocol_=std::make_shared<Protocol>();
    State state=kDeviceStateSpeaking;
    ListeningMode listening_mode_=kListeningModeAutoStop;
    bool aborted_=false, play_popup_on_listening_=false;
    bool tts_start_pending_=true, tts_accepting_=true;
    std::mutex tts_buffer_mutex_;
    int pending_tts=8, begins=0;
    struct Sink {
        std::vector<int> playback{1,2,3,4};
        int send_packets=3, resets=0, sounds=0;
        bool wake=false;
        std::string GetLastWakeWord() { return "Hi,ESP"; }
        bool PopPacketFromSendQueue() { if (send_packets==0) return false; --send_packets; return true; }
        void ResetDecoder() { ++resets; playback.clear(); }
        void PlaySound(int) { ++sounds; }
        void EnableWakeWordDetection(bool enable) { wake=enable; }
    } audio_service_;
    State GetDeviceState() { return state; }
    bool SetDeviceState(State next) {
        if (next==kDeviceStateListening) {
            // Listening must start in silence, not after draining a radio backlog.
            assert(audio_service_.playback.empty());
            assert(aborted_ && !tts_accepting_ && !tts_start_pending_ && pending_tts==0);
        }
        state=next;
        return true;
    }
    void ClearTtsBufferLocked() { pending_tts=0; }
    ListeningMode GetDefaultListeningMode() const { return kListeningModeAutoStop; }
    void BeginWakeWordInvoke(const std::string&) { ++begins; }
    void StopNotification() { state=kDeviceStateIdle; }
    bool HasVoiceCommands() { return false; }
    static bool IsLocalVoiceCommandState(State) { return false; }
    void HandleWakeWordDetectedEvent();
    void AbortSpeaking(AbortReason);
    void CancelTts();
    void SetListeningMode(ListeningMode);
};
@methods
int main() {
    Application speaking;
    speaking.HandleWakeWordDetectedEvent();
    assert(speaking.protocol_->aborts==1);
    assert(speaking.state==kDeviceStateListening);
    assert(speaking.play_popup_on_listening_);
    assert(speaking.audio_service_.resets==1);
    assert(speaking.audio_service_.send_packets==0);
    // An unsolicited late downlink packet remains gated by CancelTts.
    assert(!speaking.tts_accepting_ && speaking.pending_tts==0);

    Application listening;
    listening.state=kDeviceStateListening;
    listening.HandleWakeWordDetectedEvent();
    assert(listening.protocol_->aborts==1 && listening.protocol_->starts==1);
    assert(listening.audio_service_.playback.empty());
    assert(listening.audio_service_.sounds==1 && listening.audio_service_.wake);

    Application idle;
    idle.state=kDeviceStateIdle;
    idle.HandleWakeWordDetectedEvent();
    assert(idle.begins==1 && idle.protocol_->aborts==0);

    Application closed;
    closed.protocol_.reset();
    closed.HandleWakeWordDetectedEvent();
    assert(closed.audio_service_.resets==0 && !closed.aborted_);
}
'''.replace('@methods', methods)
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / 'wake.cc'
            exe = Path(directory) / 'wake-test'
            src.write_text(code, encoding='utf8')
            subprocess.run(['c++', '-std=c++17', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    unittest.main()
