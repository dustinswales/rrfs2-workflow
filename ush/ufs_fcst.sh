#!/usr/bin/env bash
# Configure appropriate UFS settings for the fcst task
# (sourced by exrrfs_fcst.sh when DO_UFS=TRUE; only UFS-MPAS specific steps are here)
#
# shellcheck disable=SC2154,SC2153,SC2034
#
if [[ "${START_TYPE}" == "cold" ]]; then
  warm_start=.false.
  ic_filename=init.nc
else
  warm_start=.true.
  ic_filename=mpasout.nc
fi
#
# determine regional or not, genereate the LBC list in time order
#
if [[ "${MESH_NAME}" == global* ]]; then
  regional=.false.
  lbc_list="'none'"
else
  regional=.true.
  lbc_list=""
  i=0
  # list 4 files each line
  for lbc_file in lbc.*.nc; do
    if (( i > 0 )); then
      lbc_list+=","
      if (( i % 4 == 0 )); then
        lbc_list+=$'\n                 '
      else
        lbc_list+=" "
      fi
    fi
    lbc_list+="'${lbc_file}'"
    i=$(( i + 1 ))
  done
fi
#
#  output frequency of history.nc, restart.nc, or mapsout.nc
#
if [[ "${history_interval,,}" == "none" ]]; then
  output_fh="0 ${fcst_len_hrs_thiscyc}"
else
  output_fh="0 $(seq "$(( 10#${history_interval%%:*} ))" "$(( 10#${history_interval%%:*} ))" "$(( 10#${fcst_len_hrs_thiscyc} ))" | paste -sd ' ')"
fi
if [[ "${restart_interval,,}" == "none" ]]; then
  restart_fh=${fcst_len_hrs_thiscyc}  # UFSATM needs at least one restart time
else
  restart_fh=$(seq "$(( 10#${restart_interval%%:*} ))" "$(( 10#${restart_interval%%:*} ))" "$(( 10#${fcst_len_hrs_thiscyc} ))" | paste -sd ' ')
fi
mpasout_fh_line=""
[[ -n "${mpasout_fh}" ]] && mpasout_fh_line="mpasout_fh:             ${mpasout_fh}"
#
# generate input.nml, model_configure, ufs.configure and constituents.xml  on the fly
#   MPAS and CCPP settings in input.nml, fcst length/output times in model_configure, ESMF/PIO layout in ufs.configure
#
ufs_debug=".false."
ccpp_suite=${UFS_CCPP_SUITE:-MPAS_RRFSv2_alpha}
blocksize=${UFS_BLOCK_SIZE:-32}
dt_dyn=${dt}
dt_atmos=${dt}
radt_sec=$(( 10#${radt} * 60 ))
fhzero=${history_interval%%:*}
[[ "${fhzero,,}" == "none" ]] && fhzero=${fcst_len_hrs_thiscyc}
start_year=${CDATE:0:4}
start_month=${CDATE:4:2}
start_day=${CDATE:6:2}
start_hour=${CDATE:8:2}
last_pet=$(( NTASKS - 1 ))
for f in input.nml model_configure ufs.configure; do
  file_content=$(< "${PARMrrfs}/ufs_mpas/${f}") # read in all content
  eval "echo \"${file_content}\"" > "${f}"
done
${cpreq} "${PARMrrfs}/ufs_mpas/constituents.xml" .
rm namelist.atmosphere streams.atmosphere  # UFS-MPAS does not need these
