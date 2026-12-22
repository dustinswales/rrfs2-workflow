#!/usr/bin/env bash
# Configure appropriate UFS settings for the fcst task
# (sourced by exrrfs_fcst.sh when DO_UFS=TRUE; only UFS-MPAS specific steps are here)
#
# shellcheck disable=SC2154,SC2153
#
if [[ "${START_TYPE}" == "cold" ]]; then
  warm_start=.false.
  ic_filename=init.nc
  invariant_filename=""
else
  warm_start=.true.
  ic_filename=mpasout.nc
  invariant_filename=invariant.nc
fi
#
# genereate the LBC list in time order (one file per line in input.nml)
#
if [[ "${MESH_NAME}" == global* ]]; then
  regional=.false.
  lbc_list="'none'"
else
  regional=.true.
  lbc_end=$(( (10#${fcst_len_hrs_thiscyc} + 10#${lbc_interval} - 1) / 10#${lbc_interval} * 10#${lbc_interval} ))  # cover the end of the forecast
  lbc_list=""
  for fhr in $(seq 0 "$(( 10#${lbc_interval} ))" "${lbc_end}"); do
    CDATEp=$( ${NDATE} "${fhr}" "${CDATE}" )
    timestr=$(date -d "${CDATEp:0:8} ${CDATEp:8:2}" +%Y-%m-%d_%H.%M.%S)
    if [[ -n "${lbc_list}" ]]; then
      lbc_list+=$',\n                 '
    fi
    lbc_list+="'lbc.${timestr}.nc'"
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
