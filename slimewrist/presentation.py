"""Read-only telemetry presentation shared by desktop and wrist renderers.

Progress describes the minimum observation time, never gyro calibration.
No estimates or interpolated samples are added to the source telemetry.
"""
from .model import MIN_WARMUP, MAX_TEMP_GAP


def warmup_progress(row):
    phase=getattr(row,'thermal_phase','initial')
    if phase=='no_data':return 0., 'Нет свежих данных'
    if row.state == 'нет связи' or row.color in ('blue', 'red', 'muted'):
        return 0., 'Нет оценки' if row.state != 'нет связи' else 'Не подключён'
    if phase=='adjusting':return 1., 'Температура меняется'
    if row.ready:
        return 1., 'Температура стабильна'
    seconds = getattr(row, 'observed_seconds', row.online_min * 60)
    if seconds < 30:
        return 0., row.state
    value = min(1., max(0., seconds / MIN_WARMUP))
    return value, ('Проверяем стабильность' if value == 1 else f'Прогрев · {round(value * 100)} %')


def trace_segments(samples):
    """Preserve packet gaps; never suggest a continuous measurement across them."""
    segments = []
    for stamp, value in samples:
        if not segments or stamp - segments[-1][-1][0] > MAX_TEMP_GAP:
            segments.append([])
        segments[-1].append((stamp, value))
    return segments
