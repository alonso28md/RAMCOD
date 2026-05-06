function filtered = emg_filter(raw_data, fs, varargin)
% EMG_FILTER  Zero-phase Butterworth bandpass filter for EMG signals.
%
%   filtered = EMG_FILTER(raw_data, fs)
%   filtered = EMG_FILTER(raw_data, fs, 'LowHz', 10, 'HighHz', 200, 'Order', 2)
%
%   Parameters
%   ----------
%   raw_data : (N x M) double
%       Raw ADC samples. N = samples, M = sensors (columns).
%   fs       : double
%       Sample rate in Hz.
%
%   Optional Name-Value pairs
%   -------------------------
%   'LowHz'  — High-pass cutoff (default 10 Hz).  Removes baseline wander.
%   'HighHz' — Low-pass  cutoff (default 200 Hz). Removes HF noise.
%   'Order'  — Butterworth filter order (default 2).
%
%   Returns
%   -------
%   filtered : (N x M) double
%       Band-pass filtered signal, zero-phase (filtfilt).
%
%   Notes
%   -----
%   filtfilt is used to achieve zero group delay. This is critical for
%   accurate activation timing — a causal filter would delay the RMS
%   envelope by half the window length (~25 ms at 1 kHz).
%
%   Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026

    % ── Parse optional arguments ──────────────────────────────────────
    p = inputParser();
    addRequired(p,  'raw_data');
    addRequired(p,  'fs');
    addParameter(p, 'LowHz',  10,  @(x) isnumeric(x) && x > 0);
    addParameter(p, 'HighHz', 200, @(x) isnumeric(x) && x > 0);
    addParameter(p, 'Order',  2,   @(x) isnumeric(x) && x > 0);
    parse(p, raw_data, fs, varargin{:});

    lowHz  = p.Results.LowHz;
    highHz = p.Results.HighHz;
    order  = p.Results.Order;

    % ── Input validation ──────────────────────────────────────────────
    nyq = fs / 2;
    if lowHz >= nyq || highHz >= nyq
        error('emg_filter:invalidCutoff', ...
              'Cutoff frequencies must be below Nyquist (%.1f Hz).', nyq);
    end
    if lowHz >= highHz
        error('emg_filter:invalidCutoff', ...
              'LowHz (%.1f) must be less than HighHz (%.1f).', lowHz, highHz);
    end
    if size(raw_data, 1) < 3 * order + 1
        % Window too short for filtfilt — return raw data unchanged
        filtered = double(raw_data);
        return;
    end

    % ── Filter design ─────────────────────────────────────────────────
    [b, a] = butter(order, [lowHz highHz] / nyq, 'bandpass');

    % ── Apply zero-phase filter to each column ────────────────────────
    filtered = filtfilt(b, a, double(raw_data));
end
