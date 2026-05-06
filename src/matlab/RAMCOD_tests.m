%% RAMCOD_tests.m
% Unit tests for the RAMCOD MATLAB signal processing functions.
%
% Run from MATLAB command window:
%   >> run('RAMCOD_tests.m')
%
% Or with the testing framework:
%   >> results = runtests('RAMCOD_tests.m');
%   >> table(results)
%
% Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026

fprintf('\n══════════════════════════════════════════\n');
fprintf('  RAMCOD Signal Processing — Unit Tests   \n');
fprintf('══════════════════════════════════════════\n\n');

passes = 0;  fails = 0;

% ── Helpers ───────────────────────────────────────────────────────────
function assert_near(actual, expected, tol, name)
    if abs(actual - expected) <= tol
        fprintf('  ✔  %s\n', name);
    else
        fprintf('  ✖  %s  (got %.4f, expected %.4f ± %.4f)\n', name, actual, expected, tol);
        error('Test failed: %s', name);
    end
end

function assert_true(val, name)
    if val
        fprintf('  ✔  %s\n', name);
    else
        fprintf('  ✖  %s\n', name);
        error('Test failed: %s', name);
    end
end

%% ── emg_filter ───────────────────────────────────────────────────────
fprintf('── emg_filter ──\n');
fs   = 1000;
t    = (0:999)' / fs;
sig  = sin(2*pi*50*t) + 0.5*sin(2*pi*5*t) + 0.3*sin(2*pi*300*t);
data = repmat(sig, 1, 4);

try
    filt = emg_filter(data, fs);
    assert_true(size(filt,1)==1000 && size(filt,2)==4, 'emg_filter: output shape matches input');

    % Power at 5 Hz (below passband) should be strongly attenuated
    below = sin(2*pi*5*t);
    data_below = repmat(below, 1, 4);
    filt_below = emg_filter(data_below, fs);
    assert_true(rms(filt_below(:,1)) < 0.05, 'emg_filter: 5 Hz attenuated (<5% power)');

    % Power at 50 Hz (in passband) should be preserved
    in_band = sin(2*pi*50*t);
    data_in  = repmat(in_band, 1, 4);
    filt_in  = emg_filter(data_in, fs);
    assert_true(rms(filt_in(:,1)) > 0.5, 'emg_filter: 50 Hz signal preserved (>50%)');

    passes = passes + 3;
catch e
    fprintf('  ERROR: %s\n', e.message);
    fails = fails + 1;
end

%% ── emg_rms ──────────────────────────────────────────────────────────
fprintf('\n── emg_rms ──\n');
try
    known = ones(100, 4) * 3.0;     % constant signal of value 3 → RMS = 3
    [rms_v, rect] = emg_rms(known);
    assert_near(rms_v(1), 3.0, 0.001, 'emg_rms: constant signal RMS = 3.0');
    assert_near(rms_v(2), 3.0, 0.001, 'emg_rms: all columns equal');
    assert_true(all(rect(:) >= 0), 'emg_rms: rectified output non-negative');

    neg = -ones(100, 4) * 5;
    [rms_neg, ~] = emg_rms(neg);
    assert_near(rms_neg(1), 5.0, 0.001, 'emg_rms: negative values handled correctly');

    passes = passes + 4;
catch e
    fprintf('  ERROR: %s\n', e.message);
    fails = fails + 1;
end

%% ── emg_calibrate ────────────────────────────────────────────────────
fprintf('\n── emg_calibrate ──\n');
try
    rest = 10 * randn(10000, 4);   % Simulated rest noise (~10 RMS)
    profile = emg_calibrate(rest, [1 2]);

    assert_true(profile.is_calibrated, 'emg_calibrate: is_calibrated flag set');
    assert_true(profile.rms_baseline(1) > 0, 'emg_calibrate: S1 baseline > 0');
    assert_true(profile.rms_baseline(2) > 0, 'emg_calibrate: S2 baseline > 0');
    assert_true(profile.rms_baseline(3) == 0, 'emg_calibrate: S3 baseline = 0 (not active)');
    assert_near(profile.rms_baseline(1), 10, 2.0, 'emg_calibrate: S1 RMS ≈ 10');

    passes = passes + 5;
catch e
    fprintf('  ERROR: %s\n', e.message);
    fails = fails + 1;
end

%% ── emg_activate ─────────────────────────────────────────────────────
fprintf('\n── emg_activate ──\n');
try
    profile.rms_baseline  = [10 10 0 0];
    profile.is_calibrated = true;
    sensitivity = [3 3 3 3];

    % S1 fires: rms_vals(1) = 35 > 3×10 = 30
    [cmd, snsr] = emg_activate([35 5 0 0], profile, sensitivity, 6);
    assert_true(cmd == 6, 'emg_activate: S1 fires → cmd=6');
    assert_true(snsr == 1, 'emg_activate: activated_sensor=1');

    % S1 does NOT fire when next_cmd=2 (awaiting S2)
    [cmd2, ~] = emg_activate([35 5 0 0], profile, sensitivity, 2);
    assert_true(cmd2 == 0, 'emg_activate: S1 ignored when next_cmd=2');

    % S2 fires: rms_vals(2) = 40 > 30
    [cmd3, snsr3] = emg_activate([5 40 0 0], profile, sensitivity, 2);
    assert_true(cmd3 == 2, 'emg_activate: S2 fires → cmd=2');
    assert_true(snsr3 == 2, 'emg_activate: activated_sensor=2');

    % Neither fires: both below threshold
    [cmd4, ~] = emg_activate([5 5 0 0], profile, sensitivity, 6);
    assert_true(cmd4 == 0, 'emg_activate: no activation below threshold → cmd=0');

    % Not calibrated → no activation
    profile.is_calibrated = false;
    [cmd5, ~] = emg_activate([100 100 0 0], profile, sensitivity, 6);
    assert_true(cmd5 == 0, 'emg_activate: no activation when not calibrated');

    passes = passes + 5;
catch e
    fprintf('  ERROR: %s\n', e.message);
    fails = fails + 1;
end

%% ── Summary ──────────────────────────────────────────────────────────
fprintf('\n══════════════════════════════════════════\n');
fprintf('  Results: %d passed, %d failed\n', passes, fails);
fprintf('══════════════════════════════════════════\n\n');

if fails > 0
    error('RAMCOD_tests: %d test(s) failed.', fails);
end
