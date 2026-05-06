function [cmd, activated_sensor] = emg_activate(rms_vals, noise_profile, sensitivity, next_cmd)
% EMG_ACTIVATE  Decide whether to fire a servo command based on EMG RMS.
%
%   [cmd, activated_sensor] = EMG_ACTIVATE(rms_vals, noise_profile, sensitivity, next_cmd)
%
%   Parameters
%   ----------
%   rms_vals      : (1x4) double
%       Current RMS values per sensor for the latest processing window.
%
%   noise_profile : struct  (output of emg_calibrate)
%       Must contain .rms_baseline (1x4) and .is_calibrated logical.
%
%   sensitivity   : (1x4) double  OR scalar
%       Per-sensor sensitivity multiplier. Activation fires when:
%           rms_vals(s) > sensitivity(s) × noise_profile.rms_baseline(s)
%       Typical range: 2–5. Default used by GUI: 3.
%
%   next_cmd      : integer  (6 or 2)
%       The expected next command in the alternating sequence.
%       6 → sensor 1 should trigger next.
%       2 → sensor 2 should trigger next.
%       Pass [] to disable alternation (both sensors active simultaneously).
%
%   Returns
%   -------
%   cmd              : uint8 | 0
%       Servo command byte to send to Arduino.
%       6–9  → Sensor 1 activation (servo Position A)
%       2–4  → Sensor 2 activation (servo Position B)
%       0    → No activation
%
%   activated_sensor : integer | 0
%       1-indexed sensor that fired, or 0 if none.
%
%   Notes
%   -----
%   The refractory period is NOT managed here — it is the caller's
%   responsibility (ActivationController in Python, or the GUI loop
%   in MATLAB standalone mode) to enforce the cooldown.
%
%   Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026

    cmd              = uint8(0);
    activated_sensor = 0;

    % ── Guard: must be calibrated ─────────────────────────────────────
    if ~noise_profile.is_calibrated
        return;
    end

    % ── Expand scalar sensitivity to vector ───────────────────────────
    if isscalar(sensitivity)
        sensitivity = repmat(sensitivity, 1, 4);
    end

    % ── Evaluate sensor 1 ─────────────────────────────────────────────
    threshold_s1 = sensitivity(1) * noise_profile.rms_baseline(1);
    s1_active    = rms_vals(1) > threshold_s1;

    % ── Evaluate sensor 2 ─────────────────────────────────────────────
    threshold_s2 = sensitivity(2) * noise_profile.rms_baseline(2);
    s2_active    = rms_vals(2) > threshold_s2;

    % ── Apply alternating logic ───────────────────────────────────────
    if isempty(next_cmd)
        % No alternation — fire whichever is above threshold (S1 priority)
        if s1_active
            cmd = uint8(6);   activated_sensor = 1;
        elseif s2_active
            cmd = uint8(2);   activated_sensor = 2;
        end
    else
        if s1_active && next_cmd == 6
            cmd = uint8(6);   activated_sensor = 1;
        elseif s2_active && next_cmd == 2
            cmd = uint8(2);   activated_sensor = 2;
        end
    end
end
