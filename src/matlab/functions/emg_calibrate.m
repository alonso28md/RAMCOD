function noise_profile = emg_calibrate(filtered_data, active_sensors)
% EMG_CALIBRATE  Compute baseline noise statistics from a rest capture.
%
%   noise_profile = EMG_CALIBRATE(filtered_data, active_sensors)
%
%   Parameters
%   ----------
%   filtered_data  : (N x 4) double
%       Band-pass filtered EMG captured while muscles are fully relaxed.
%       N = total samples, 4 columns (one per sensor).
%
%   active_sensors : (1 x K) integer  — 1-indexed
%       Indices of sensors that were active during calibration.
%       Example: [1 2] for sensors 1 and 2.
%
%   Returns
%   -------
%   noise_profile : struct with fields
%       .rms_baseline  (1x4) double — RMS of resting signal per sensor
%       .mean_baseline (1x4) double — Mean of resting signal per sensor
%       .std_baseline  (1x4) double — Std dev of resting signal per sensor
%       .active        (1xK) int    — Which sensors were calibrated
%       .is_calibrated logical      — Always true on successful return
%       .timestamp     char         — ISO-8601 timestamp of calibration
%
%   Usage
%   -----
%       profile = emg_calibrate(rest_data, [1 2]);
%       % profile.rms_baseline(1) → baseline RMS for sensor 1
%
%   Notes
%   -----
%   Activation threshold is computed in emg_activate() as:
%       RMS_window > sensitivity × profile.rms_baseline(s)
%   A baseline RMS < 20 ADC units is considered good electrode contact.
%   If baseline RMS > 60, reposition electrodes or check skin preparation.
%
%   Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026

    % ── Initialise output ─────────────────────────────────────────────
    noise_profile.rms_baseline  = zeros(1, 4);
    noise_profile.mean_baseline = zeros(1, 4);
    noise_profile.std_baseline  = zeros(1, 4);
    noise_profile.active        = active_sensors(:)';
    noise_profile.is_calibrated = false;
    noise_profile.timestamp     = datestr(now, 'yyyy-mm-ddTHH:MM:SS');

    % ── Input validation ──────────────────────────────────────────────
    if isempty(filtered_data)
        warning('emg_calibrate:emptyData', 'filtered_data is empty — returning zero baseline.');
        return;
    end
    if size(filtered_data, 2) < 4
        error('emg_calibrate:badShape', ...
              'filtered_data must have 4 columns (one per sensor). Got %d.', ...
              size(filtered_data, 2));
    end

    % ── Compute statistics per active sensor ──────────────────────────
    for s = active_sensors(:)'
        if s < 1 || s > 4
            warning('emg_calibrate:invalidSensor', 'Sensor index %d out of range [1-4] — skipped.', s);
            continue;
        end
        col = filtered_data(:, s);
        noise_profile.rms_baseline(s)  = sqrt(mean(col .^ 2));
        noise_profile.mean_baseline(s) = mean(col);
        noise_profile.std_baseline(s)  = std(col);
    end

    noise_profile.is_calibrated = true;

    % ── Quality warning ───────────────────────────────────────────────
    for s = active_sensors(:)'
        if noise_profile.rms_baseline(s) > 60
            warning('emg_calibrate:highBaseline', ...
                    'Sensor %d baseline RMS = %.1f (>60). Check electrode placement.', ...
                    s, noise_profile.rms_baseline(s));
        end
    end
end
