function [rms_vals, rectified] = emg_rms(filtered_window)
% EMG_RMS  Compute RMS envelope and full-wave rectification per sensor.
%
%   [rms_vals, rectified] = EMG_RMS(filtered_window)
%
%   Parameters
%   ----------
%   filtered_window : (N x M) double
%       Band-pass filtered EMG data. N = samples, M = sensors.
%
%   Returns
%   -------
%   rms_vals  : (1 x M) double
%       Root Mean Square of each sensor column.
%       RMS ≈ signal energy ≈ proxy for muscle force magnitude.
%
%   rectified : (N x M) double
%       Full-wave rectified signal |x|.
%       Used for visual envelope display.
%
%   Notes
%   -----
%   RMS is preferred over peak amplitude for EMG activation detection
%   because it is more stable across electrode placement variations and
%   less sensitive to single-sample outliers.
%
%   Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026

    if isempty(filtered_window)
        rms_vals  = zeros(1, 4);
        rectified = zeros(0, 4);
        return;
    end

    rectified = abs(filtered_window);
    rms_vals  = sqrt(mean(filtered_window .^ 2, 1));   % column-wise RMS
end
