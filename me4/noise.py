"""Optional local SpeexDSP denoising; no audio is stored or transmitted here."""
import ctypes
import ctypes.util
import os
import sys


class SpeexDenoiser:
    """Stateful 16 kHz mono PCM16 preprocessing in 10 ms blocks."""
    def __init__(self, suppression_db=-18):
        if not -40 <= suppression_db <= -3:
            raise ValueError('ME4_NOISE_SUPPRESS_DB must be between -40 and -3')
        name = ctypes.util.find_library('speexdsp')
        if not name:
            raise RuntimeError('SpeexDSP not found; install libspeexdsp1 or disable ME4_NOISE_FILTER')
        try:
            self.lib = ctypes.CDLL(name)
            self.lib.speex_preprocess_state_init.argtypes = [ctypes.c_int, ctypes.c_int]
            self.lib.speex_preprocess_state_init.restype = ctypes.c_void_p
            self.lib.speex_preprocess_state_destroy.argtypes = [ctypes.c_void_p]
            self.lib.speex_preprocess_run.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16)]
            self.lib.speex_preprocess_run.restype = ctypes.c_int
            self.lib.speex_preprocess_ctl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            self.lib.speex_preprocess_ctl.restype = ctypes.c_int
            self.state = self.lib.speex_preprocess_state_init(160, 16000)
        except (OSError, AttributeError) as exc:
            raise RuntimeError('Unable to load SpeexDSP; check the installed library') from exc
        if not self.state:
            raise RuntimeError('Unable to initialize SpeexDSP noise suppression')
        # Denoising on; do not enable AGC, VAD, or echo suppression.
        try:
            for request, value in ((0, 1), (2, 0), (18, suppression_db)):
                arg = ctypes.c_int(value)
                if self.lib.speex_preprocess_ctl(self.state, request, ctypes.byref(arg)) != 0:
                    raise RuntimeError('Unable to configure SpeexDSP noise suppression')
        except BaseException:
            self.close()
            raise

    def process(self, frame):
        if not self.state:
            raise RuntimeError('Noise suppressor is closed')
        if len(frame) != 960:
            raise ValueError('Noise suppressor requires one 30 ms PCM16 frame')
        if sys.byteorder != 'little':
            raise RuntimeError('SpeexDSP audio filtering requires a little-endian host')
        samples = (ctypes.c_int16 * 480).from_buffer_copy(frame)
        for offset in (0, 160, 320):
            block = ctypes.cast(ctypes.byref(samples, offset * 2), ctypes.POINTER(ctypes.c_int16))
            self.lib.speex_preprocess_run(self.state, block)
        return bytes(samples)

    def close(self):
        if self.state:
            self.lib.speex_preprocess_state_destroy(self.state)
            self.state = None


def configured_filter():
    mode = os.getenv('ME4_NOISE_FILTER', 'off')
    if mode == 'off': return None
    if mode != 'speex': raise ValueError('ME4_NOISE_FILTER must be off or speex')
    try:
        db = int(os.getenv('ME4_NOISE_SUPPRESS_DB', '-18'))
    except ValueError as exc:
        raise ValueError('ME4_NOISE_SUPPRESS_DB must be between -40 and -3') from exc
    return SpeexDenoiser(db)
