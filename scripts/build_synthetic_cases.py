import argparse
import json
import random
from pathlib import Path


FAULT_TEMPLATES = [
    {
        "fault_type": "weather_humidity",
        "affected_subsystem": ["weather", "dome"],
        "symptom": "image background increased and several frames were flagged as low quality",
        "evidence": [
            ("weather_log", "relative humidity rose from 54% to 91%"),
            ("dome_log", "dome slit remained open while humidity exceeded the warning threshold"),
            ("observation_log", "image background increased by 38% compared with the previous exposure"),
        ],
        "distractors": [
            ("ccd_log", "CCD temperature stayed stable at -80.1 C"),
            ("mount_log", "tracking RMS remained below 0.35 arcsec"),
        ],
        "diagnosis": "High humidity likely degraded the observing condition and increased image background.",
        "recommended_actions": [
            "Check humidity threshold settings.",
            "Inspect dome closure policy during high humidity.",
        ],
    },
    {
        "fault_type": "seeing_degradation",
        "affected_subsystem": ["weather"],
        "symptom": "stellar FWHM increased sharply during the observing block",
        "evidence": [
            ("observation_log", "median FWHM increased from 2.1 arcsec to 5.0 arcsec"),
            ("weather_log", "seeing monitor reported unstable seeing between 4.5 and 5.2 arcsec"),
            ("observation_log", "source ellipticity stayed normal while FWHM increased"),
        ],
        "distractors": [
            ("focus_log", "focus offset changed by only 0.02 mm"),
            ("ccd_log", "CCD temperature stayed within 0.2 C of the set point"),
        ],
        "diagnosis": "Poor atmospheric seeing is the most likely cause of the degraded image sharpness.",
        "recommended_actions": [
            "Compare FWHM with seeing monitor records.",
            "Mark affected frames for lower-quality calibration.",
        ],
    },
    {
        "fault_type": "ccd_temperature",
        "affected_subsystem": ["CCD"],
        "symptom": "dark current and hot pixels increased during science exposures",
        "evidence": [
            ("ccd_log", "CCD temperature rose from -80 C to -61 C"),
            ("device_log", "cooler power reached 100% but temperature did not recover"),
            ("observation_log", "hot pixel count increased after the temperature excursion"),
        ],
        "distractors": [
            ("weather_log", "humidity stayed below 45%"),
            ("mount_log", "pointing correction stayed below 0.4 arcsec"),
        ],
        "diagnosis": "CCD cooling instability likely caused higher dark current and hot pixel contamination.",
        "recommended_actions": [
            "Inspect cooler status and power supply.",
            "Exclude affected dark and science frames from calibration.",
        ],
    },
    {
        "fault_type": "dome_tracking",
        "affected_subsystem": ["dome", "mount"],
        "symptom": "flux dropped periodically although the sky condition was stable",
        "evidence": [
            ("dome_log", "dome azimuth lagged telescope azimuth by 18 degrees"),
            ("observation_log", "stellar flux dropped every time dome lag exceeded 15 degrees"),
            ("weather_log", "cloud sensor stayed clear during the flux drops"),
        ],
        "distractors": [
            ("ccd_log", "CCD temperature stayed stable at -79.9 C"),
            ("focus_log", "focus quality metric stayed within the normal range"),
        ],
        "diagnosis": "Dome tracking lag likely vignetted the telescope aperture and caused periodic flux loss.",
        "recommended_actions": [
            "Check dome azimuth encoder and synchronization.",
            "Compare flux drops with dome-telescope azimuth difference.",
        ],
    },
    {
        "fault_type": "pointing_error",
        "affected_subsystem": ["mount"],
        "symptom": "targets were repeatedly offset from the detector center",
        "evidence": [
            ("mount_log", "pointing residual increased to 42 arcsec after the slew"),
            ("observation_log", "target centroid appeared near the detector edge"),
            ("schedule_log", "the error started after switching to a low-elevation target"),
        ],
        "distractors": [
            ("weather_log", "seeing stayed near 2.0 arcsec"),
            ("ccd_log", "readout noise stayed at the nominal level"),
        ],
        "diagnosis": "Mount pointing error likely caused the target offset from the detector center.",
        "recommended_actions": [
            "Run a pointing model check.",
            "Recenter target and inspect recent slew commands.",
        ],
    },
    {
        "fault_type": "focus_drift",
        "affected_subsystem": ["focus"],
        "symptom": "images became gradually blurred while weather remained acceptable",
        "evidence": [
            ("focus_log", "focus position drifted by 0.38 mm over 40 minutes"),
            ("observation_log", "FWHM increased gradually from 2.2 arcsec to 3.8 arcsec"),
            ("weather_log", "seeing monitor stayed between 2.0 and 2.3 arcsec"),
        ],
        "distractors": [
            ("ccd_log", "CCD temperature stayed stable"),
            ("dome_log", "dome azimuth followed telescope azimuth within 2 degrees"),
        ],
        "diagnosis": "Focus drift likely caused gradual image degradation.",
        "recommended_actions": [
            "Trigger autofocus.",
            "Check temperature compensation for the focus stage.",
        ],
    },
    {
        "fault_type": "power_or_network",
        "affected_subsystem": ["power", "network"],
        "symptom": "observations paused and several device commands timed out",
        "evidence": [
            ("network_log", "control network latency exceeded 2500 ms"),
            ("power_log", "UPS reported a short voltage dip at the same time"),
            ("observation_log", "exposure sequence paused after repeated command timeout"),
        ],
        "distractors": [
            ("weather_log", "sky condition remained photometric"),
            ("focus_log", "focus stage reported no movement error"),
        ],
        "diagnosis": "Network or power instability likely interrupted device control commands.",
        "recommended_actions": [
            "Inspect UPS event log.",
            "Check network switch and control computer logs.",
        ],
    },
    {
        "fault_type": "schedule_conflict",
        "affected_subsystem": ["scheduler"],
        "symptom": "the requested target was not observed during its planned time window",
        "evidence": [
            ("schedule_log", "two programs were assigned to the same telescope time slot"),
            ("observation_log", "the telescope executed the calibration program instead of the science target"),
            ("maintenance_note", "operator confirmed a duplicated schedule entry"),
        ],
        "distractors": [
            ("weather_log", "weather condition was acceptable for the missed target"),
            ("mount_log", "mount slews completed normally"),
        ],
        "diagnosis": "A duplicated schedule entry likely caused the wrong observing program to run.",
        "recommended_actions": [
            "Inspect scheduler conflict handling.",
            "Regenerate the observing queue for the affected night.",
        ],
    },
]


TARGETS = ["M31", "M42", "NGC 4151", "M51", "Kepler-22", "Vega", "M101", "NGC 7000"]
MODES = ["imaging", "time_series", "spectroscopy"]
TELESCOPES = ["TJU-1m", "TJU-60cm", "Xinglong-80cm"]


def format_time(hour, minute):
    return f"{hour:02d}:{minute:02d}"


def make_case(case_idx, template, rng):
    start_hour = rng.choice([20, 21, 22, 23, 0, 1, 2, 3])
    start_minute = rng.choice([0, 5, 10, 15, 20, 25, 30])
    end_minute = start_minute + rng.choice([20, 25, 30, 35])
    end_hour = start_hour
    if end_minute >= 60:
        end_hour = (end_hour + 1) % 24
        end_minute -= 60

    start_time = format_time(start_hour, start_minute)
    end_time = format_time(end_hour, end_minute)
    time_window = f"{start_time}-{end_time}"
    target = rng.choice(TARGETS)
    telescope = rng.choice(TELESCOPES)
    mode = rng.choice(MODES)
    case_id = f"case_{case_idx:04d}"

    logs = []
    evidence_ids = []

    pre_time = format_time(start_hour, max(0, start_minute - 5))
    logs.append(
        {
            "log_id": f"{case_id}_log_0001",
            "source": "observation_log",
            "time": pre_time,
            "text": f"Started {mode} observation of {target}; initial quality checks were normal.",
        }
    )

    for idx, (source, text) in enumerate(template["evidence"], start=2):
        log_id = f"{case_id}_log_{idx:04d}"
        evidence_ids.append(log_id)
        logs.append(
            {
                "log_id": log_id,
                "source": source,
                "time": format_time(start_hour, (start_minute + 4 * idx) % 60),
                "text": text,
            }
        )

    for offset, (source, text) in enumerate(template["distractors"], start=2 + len(template["evidence"])):
        logs.append(
            {
                "log_id": f"{case_id}_log_{offset:04d}",
                "source": source,
                "time": format_time(start_hour, (start_minute + 5 * offset) % 60),
                "text": text,
            }
        )

    rng.shuffle(logs)

    return {
        "case_id": case_id,
        "question": f"{time_window} {target} observation quality was abnormal. Please diagnose the likely cause.",
        "context": {
            "telescope": telescope,
            "date": "2026-06-25",
            "target": target,
            "observation_mode": mode,
        },
        "logs": logs,
        "gold": {
            "fault_type": template["fault_type"],
            "affected_subsystem": template["affected_subsystem"],
            "time_window": time_window,
            "evidence_ids": evidence_ids,
            "diagnosis": template["diagnosis"],
            "recommended_actions": template["recommended_actions"],
        },
    }


def build_cases(num_cases, seed):
    rng = random.Random(seed)
    cases = []
    for case_idx in range(1, num_cases + 1):
        template = FAULT_TEMPLATES[(case_idx - 1) % len(FAULT_TEMPLATES)]
        cases.append(make_case(case_idx, template, rng))
    return cases


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_summary(path, rows):
    counts = {}
    for row in rows:
        fault_type = row["gold"]["fault_type"]
        counts[fault_type] = counts.get(fault_type, 0) + 1

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Synthetic Cases v0\n\n")
        f.write(f"Total cases: {len(rows)}\n\n")
        f.write("## Fault Type Distribution\n\n")
        f.write("| fault type | count |\n")
        f.write("| --- | ---: |\n")
        for fault_type in sorted(counts):
            f.write(f"| {fault_type} | {counts[fault_type]} |\n")


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--num-cases", type=int, default=20)
    parser.add_argument("--seed", type=int, default=20260625)
    parser.add_argument("--out", type=str, default="data/synthetic/cases_v0.jsonl")
    parser.add_argument("--summary", type=str, default="data/synthetic/README.md")
    return parser.parse_args()


def main():
    args = parse_args()
    cases = build_cases(args.num_cases, args.seed)
    write_jsonl(Path(args.out), cases)
    write_summary(Path(args.summary), cases)
    print(f"saved {len(cases)} cases to {args.out}")
    print(f"saved summary to {args.summary}")


if __name__ == "__main__":
    main()
