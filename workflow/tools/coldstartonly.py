#!/usr/bin/env python
# Aloha!
# Convert a full cycling experiment file into a coldstart-only one for the current platform:
#   - delete all DA related settings
#   - set DO_CYC=false
#   - flatten the "case ${MACHINE} in ... esac" block down to the current platform
# The source file is left untouched; the result is written to <exp_file>_coldstartonly
import os
import re
import shutil
import subprocess
import sys
from fnmatch import fnmatch

SUFFIX = '_coldstartonly'
TOOL = os.path.basename(__file__)

# DA related variables, deleted wherever they are assigned
DA_VARS = {
    'DO_IODA', 'DO_JEDI', 'DO_NONVAR_CLOUD_ANA', 'DO_RADAR_REF', 'DO_HOFX', 'DO_PYDAMONITOR',
    'DO_RECENTER', 'DO_BLENDING', 'DO_SPINUP', 'DO_ENSEMBLE', 'DO_ENSMEAN_POST', 'DO_GETKF_POST',
    'GETKF_ONESTEP', 'COLDSTART_CYCS_DO_DA', 'DO_SFC_UPDATE', 'SFC_UPDATE_LOOK_BACK_HRS', 'NODES_GETKF',
    'SFC_UPDATE_SOURCE_DIR', 'SAVE_JEDI_ANL', 'SAVE_NONVAR_CLOUD_ANA', 'USE_THE_LATEST_SATBIAS',
    'USE_CONV_SAT_INFO', 'EMPTY_OBS_SPACE_ACTION', 'SNUDGETYPES', 'PRODSWITCH_CYCS', 'NODES_RECENTER',
    'BLENDING_CYCS', 'RECENTER_CYCS', 'RECENTER_TEMPLATE', 'HYB_WGT_ENS', 'HYB_WGT_STATIC',
    'HYB_ENS_TYPE', 'HYB_ENS_PATH', 'STATIC_BEC_MODEL', 'ENS_SIZE', 'ENS_BEC_LOOK_BACK_HRS',
    'ENS_GROUP_TOT_NUM', 'ENS_METADEP_FRAC_THRESHOLD', 'ENSMEAN_GROUP_TOTAL_NUM', 'SAT_USELIST',
    'RADARREFL_TIMELEVEL', 'HOFX_FHRS', 'OBSPATH', 'OBSPATH_NSSLMOSAIC', 'OBSPATH_AIRNOW',
    'OBS_FILENAME_PATTERN', 'NODES_DA', 'NODES_JEDIVAR', 'WALLTIME_JEDIVAR', 'STARTTIME_JEDIVAR',
    'NODES_MPAS_BLEND', 'NODES_ENSMEAN', 'WALLTIME_ENSMEAN', 'NATIVE_ENSMEAN', 'DO_CYC', 'CYC_INTERVAL',
    'WALLTIME_GETKF', 'SAVE_GETKF_ANL',
}
ENSEMBLE_VARS = {'DO_ENSEMBLE', 'DO_ENSMEAN_POST', 'ENS_SIZE', 'ENS_GROUP_TOT_NUM', 'ENS_METADEP_FRAC_THRESHOLD',
                 'NODES_ENSMEAN', 'ENSMEAN_GROUP_TOTAL_NUM'}
DA_PREFIXES = ('GSIBEC_', 'NODES_IODA_', 'WALLTIME_IODA_', 'STARTTIME_IODA_',
               'NODES_NONVAR_', 'WALLTIME_NONVAR_', 'STARTTIME_NONVAR_')

ASSIGN = re.compile(r'^\s*#*\s*export\s+([A-Za-z_][A-Za-z_0-9]*)=')
ARRAY_LOOP = re.compile(r'^\s*for\s+\w+\s+in\s+\{[0-9.]+\};\s*do\s+arr\[\$?\w+\]=')
SPINUP_HINT = re.compile(r'^\s*#\s*set as follows to start spinup')
SPINUP_COMMENTED = re.compile(r'^\s*#\s*export\s+(IC_OFFSET|COLDSTART_CYCS)=')
LOCAL_SETUP_HINT = re.compile(r'^\s*#\s*local\.setup:')
EMPTY_LINE = re.compile(r'^\s*#?\s*$')  # a blank line, or a comment line with nothing but '#'
EXPORT_DEF = re.compile(r'^export\s+([A-Za-z_][A-Za-z_0-9]*)=')
REALTIME_IF = re.compile(r'^(\s*)if\s+\[\[\s*"\$\{REALTIME\^\^\}"\s*==\s*"TRUE"\s*\]\];\s*then\b')
CASE_BEGIN = re.compile(r'^case\s+.*MACHINE.*\sin\s*$')
CASE_END = re.compile(r'^esac\s*$')
CASE_BRANCH = re.compile(r'^\s*\(?([^()]+)\)\s*$')


def is_da_var(name):
    return name in DA_VARS or name.startswith(DA_PREFIXES)


def detect_machine(tools_dir):
    machine = os.getenv('MACHINE', '')
    if not machine:
        proc = subprocess.run(
            ['bash', '-c', f'source {tools_dir}/detect_machine.sh >/dev/null 2>&1; echo "${{MACHINE}}"'],
            stdout=subprocess.PIPE, text=True)
        machine = proc.stdout.strip()
    if not machine or machine == 'UNKNOWN':
        sys.exit('ERROR: cannot determine the current platform; set MACHINE and retry')
    return machine


def case_branch_matches(pattern, machine):
    for alt in pattern.split('|'):
        alt = alt.strip().strip('"').strip("'")
        if alt != '*' and fnmatch(machine, alt):
            return True
    return False


def drop_comment_hints(lines):
    """Remove the spinup hint block and the local.setup comment, plus a bare '#' right above each."""
    out = []
    i = 0
    while i < len(lines):
        is_spinup = SPINUP_HINT.match(lines[i])
        if is_spinup or LOCAL_SETUP_HINT.match(lines[i]):
            if out and out[-1].strip() == '#':
                out.pop()
            i += 1
            while is_spinup and i < len(lines) and SPINUP_COMMENTED.match(lines[i]):
                i += 1
            continue
        out.append(lines[i])
        i += 1
    return out


def drop_realtime(lines):
    """Replace each 'if [[ "${REALTIME^^}" == "TRUE" ]]; then ... else ... fi' by its else part.
    """
    out = []
    i = 0
    while i < len(lines):
        found = REALTIME_IF.match(lines[i])
        if not found:
            out.append(lines[i])
            i += 1
            continue
        indent = len(found.group(1))
        words = []  # the else/elif/fi lines of this block: (keyword, line index)
        for j in range(i + 1, len(lines)):
            text = lines[j].lstrip()
            word = text.split()[0] if text else ''
            if len(lines[j]) - len(text) == indent and word in ('elif', 'else', 'fi'):
                words.append((word, j))
                if word == 'fi':
                    break
        if [word for word, _ in words] != ['else', 'fi']:
            sys.exit(f'ERROR: unsupported REALTIME block at line {i + 1}, expected if/else/fi only')
        else_at, fi_at = words[0][1], words[1][1]
        body = lines[else_at + 1:fi_at]
        indents = [len(ln) - len(ln.lstrip()) for ln in body if ln.strip()]
        shift = max(min(indents) - indent, 0) if indents else 0
        out += [ln[shift:] if ln.strip() else ln for ln in body]
        i = fi_at + 1
    return out


def drop_duplicate_exports(lines):
    """Keep only the last of several column-0 'export VAR=' lines; indented (conditional) ones are ignored.

    An earlier definition is kept when a line between it and the last one reads the variable,
    or when any definition spans several lines.
    """
    defs = {}  # variable name -> indexes of its column-0 definitions
    multiline = set()
    for i, line in enumerate(lines):
        found = EXPORT_DEF.match(line)
        if found:
            name = found.group(1)
            defs.setdefault(name, []).append(i)
            if line.rstrip().endswith('\\') or line.count('"') % 2 or line.count("'") % 2:
                multiline.add(name)

    drop = set()
    for name, idxs in defs.items():
        if len(idxs) < 2 or name in multiline:
            continue
        reads_name = re.compile(r'\$\{?' + name + r'\b')
        last = idxs[-1]
        for i in idxs[:-1]:
            if not any(reads_name.search(ln) for ln in lines[i + 1:last + 1]):
                drop.add(i)
    return [ln for i, ln in enumerate(lines) if i not in drop]


def collapse_empty_lines(lines):
    """Keep only the first line of each run of blank lines and bare '#' lines."""
    out = []
    for line in lines:
        if EMPTY_LINE.match(line) and out and EMPTY_LINE.match(out[-1]):
            continue
        out.append(line)
    return out


def flatten_case(lines, machine):
    """Replace the machine case block with the body of the case branch matching `machine`."""
    begin = end = -1
    for i, line in enumerate(lines):
        if begin < 0 and CASE_BEGIN.match(line):
            begin = i
        elif begin >= 0 and CASE_END.match(line):
            end = i
            break
    if end < 0:
        return lines

    body = None
    in_body = False  # a case branch pattern is only recognized between ');;' and the next pattern
    for line in lines[begin + 1:end]:
        if in_body:
            if line.strip() == ';;':
                in_body = False
                if body is not None:
                    break
            elif body is not None:
                body.append(line)
            continue
        found = CASE_BRANCH.match(line)
        if found:
            in_body = True
            if case_branch_matches(found.group(1), machine):
                body = []
    if body is None:
        return lines

    indents = [len(ln) - len(ln.lstrip()) for ln in body if ln.strip()]
    shift = min(indents) if indents else 0
    flat = [ln[shift:] if ln.strip() else ln for ln in body]
    return lines[:begin] + flat + lines[end + 1:]


def main():
    if len(sys.argv) != 2:
        sys.exit(f'usage: {TOOL} <exp_file>\n       writes <exp_file>{SUFFIX}, leaving <exp_file> untouched')
    exp_file = sys.argv[1]
    if not os.path.isfile(exp_file):
        sys.exit(f'ERROR: no such file: {exp_file}')
    out_file = os.path.basename(exp_file) + SUFFIX

    tools_dir = os.path.dirname(os.path.abspath(__file__))
    machine = detect_machine(tools_dir)

    with open(exp_file, 'r') as infile:
        lines = infile.readlines()

    # an enkf experiment keeps its ensemble settings even though they are in DA_VARS
    do_ensemble = any(re.search(r'^\s*export\s+DO_ENSEMBLE=\s*"?true', ln, re.I) for ln in lines)

    kept = []
    removed = []
    seen_array_loop = False  # keep only the first "for ...; do arr[...]=" line of FCST_LEN_HRS_CYCLES
    for line in lines:
        if ARRAY_LOOP.match(line):
            if seen_array_loop:  # igore other array lines
                continue
            seen_array_loop = True
        found = ASSIGN.match(line)
        name = found.group(1) if found else ''
        if name and is_da_var(name) and not (do_ensemble and name in ENSEMBLE_VARS):
            removed.append(name)
            continue
        kept.append(line)

    kept = drop_comment_hints(kept)
    kept = flatten_case(kept, machine)
    kept = drop_realtime(kept)
    kept = drop_duplicate_exports(kept)
    kept = collapse_empty_lines(kept)

    with open(out_file, 'w') as outfile:
        outfile.writelines(kept)
    shutil.copymode(exp_file, out_file)

    print(f'Done, coldstart-only version created at:   {out_file}')


if __name__ == '__main__':
    main()
