"""Optional small, on-device keyword model for two non-actuating commands."""
from pathlib import Path
import tempfile
import threading

KEYWORDS = '▁AS S IST ANT ▁ST O P @ME4_STOP\n▁AS S IST ANT ▁TIME @ME4_TIME\n'
MODEL_FILES = {
    'tokens': 'tokens.txt',
    'encoder': 'encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx',
    'decoder': 'decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx',
    'joiner': 'joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx',
}


class VoiceCommandModel:
    """Recognize only fixed English phrases; never infer speaker identity."""
    def __init__(self, model_directory, threshold=0.25):
        if not 0.05 <= threshold <= 0.95:
            raise ValueError('ME4_VCM_THRESHOLD must be between 0.05 and 0.95')
        try:
            import numpy as np
            import sherpa_onnx
        except ImportError as exc:
            raise RuntimeError('Voice command model dependencies are unavailable') from exc
        root = Path(model_directory)
        files = {key: str(root / name) for key, name in MODEL_FILES.items()}
        if not all(Path(path).is_file() for path in files.values()):
            raise FileNotFoundError('Voice command model files are unavailable')
        self.np = np
        self.lock = threading.Lock()
        with tempfile.TemporaryDirectory(prefix='me4-vcm-') as directory:
            keywords = Path(directory) / 'commands.txt'
            keywords.write_text(KEYWORDS, encoding='utf-8')
            self.spotter = sherpa_onnx.KeywordSpotter(**files, keywords_file=str(keywords),
                                                       keywords_threshold=threshold, num_threads=1)

    def recognize(self, pcm):
        """Return one known label or None; never retain audio or partial text."""
        if not pcm or len(pcm) % 2 or len(pcm) > 4 * 16000 * 2:
            return None
        with self.lock:
            return self._recognize(pcm)

    def _recognize(self, pcm):
        samples = self.np.frombuffer(pcm, dtype='<i2').astype(self.np.float32) / 32768
        stream = self.spotter.create_stream()
        detected = set()
        for start in range(0, len(samples), 2560):
            stream.accept_waveform(16000, samples[start:start + 2560])
            self._decode(stream, detected)
        stream.accept_waveform(16000, self.np.zeros(8000, dtype=self.np.float32))
        self._decode(stream, detected)
        return next(iter(detected)) if len(detected) == 1 else None

    def _decode(self, stream, detected):
        while self.spotter.is_ready(stream):
            self.spotter.decode_stream(stream)
            result = self.spotter.get_result(stream)
            if result:
                if result in ('ME4_STOP', 'ME4_TIME'):
                    detected.add(result)
                self.spotter.reset_stream(stream)
