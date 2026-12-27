# SPDX-License-Identifier: MPL-2.0

set shell := ["bash", "-euo", "pipefail", "-c"]

uv := "uv run --locked --no-dev"
uv_dev := "uv run --locked"
uv_deltas := "uv run --locked --no-dev --group deltas"
just := quote(just_executable()) + " --justfile " + quote(justfile())

# List the available commands.
default:
    @just --list

# Run offline tests, linters, lock validation, export, license, and pin checks.
[group('Checks')]
check:
    {{ uv_dev }} --group deltas pytest -q
    {{ uv_dev }} ruff check scripts
    {{ uv_dev }} ruff format --check scripts
    {{ uv }} -m scripts lock validate
    {{ uv }} -m scripts pins export --check
    {{ uv }} -m scripts release licenses generate --check
    {{ uv }} -m scripts pins check
    {{ uv_dev }} actionlint
    git diff --check

# Format repository Python scripts and tests.
[group('Checks')]
format:
    {{ uv_dev }} ruff format scripts

# Format, then run all repository checks.
[group('Checks')]
fix:
    {{ just }} format
    {{ just }} check

# Validate runtime.lock.toml and its patch hashes.
[group('Checks')]
validate:
    {{ uv }} -m scripts lock validate

# Verify a staged runtime tree against the lock interface and deployment target.
[group('Checks')]
verify path=".build/x86_64/candidate/Libraries":
    {{ uv }} -m scripts validate-runtime "{{ path }}"

# Pin maintenance: `just pins update [--dry-run] [--only COMPONENT]`, `check`, or `export [--check]`.
[group('Maintenance')]
pins action *args:
    {{ uv }} -m scripts pins {{ action }} {{ args }}

# Probe upstream repositories and report changed heads.
[group('Maintenance')]
monitor:
    {{ uv }} -m scripts monitor --output .build/reports/source-monitor.json

# Record a manually started Arknights scene with Metal Performance Trace.
[group('Benchmarks')]
frametime-record case seconds:
    {{ uv }} -m scripts frametime record "{{ case }}" --seconds "{{ seconds }}"

# Clone the pinned sources of a lane and apply its patches.
[group('Build')]
prepare lane="rosetta-x86_64" *args:
    {{ uv }} -m scripts lock prepare --target "{{ lane }}" {{ args }}

# Build one lane. The default mode is a candidate; `release` runs the release gates.
[group('Build')]
build lane="rosetta-x86_64" version="0.0.0-dev" mode="candidate":
    {{ uv }} -m scripts build "{{ mode }}" --target "{{ lane }}" --version "{{ version }}"

# Combine lane output directories into one release under .build/release.
[group('Release')]
combine version +inputs:
    args=(); for dir in {{ inputs }}; do args+=(--input "$dir"); done; {{ uv }} -m scripts release combine --version "{{ version }}" --output .build/release "${args[@]}"

# Write delta archives, the runtime manifest, and SHA256SUMS into a combined release directory.
[group('Release')]
deltas version dist:
    {{ uv_deltas }} -m scripts release deltas --version "{{ version }}" --dist "{{ dist }}"
    {{ uv }} -m scripts release manifest --dist "{{ dist }}"
