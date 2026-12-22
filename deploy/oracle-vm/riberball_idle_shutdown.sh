#!/bin/bash

int_idle_limit_seconds=1800
int_busy_cpu_permille=200
int_request_window_seconds=120
str_state_dir=/var/lib/riberball-idle
str_cpu_sample=/run/riberball-idle-cpu
str_cpu_stat=/sys/fs/cgroup/system.slice/system-riberball.slice/cpu.stat

mkdir -p "$str_state_dir"
int_now=$(date +%s)
int_uptime=$(cut -d. -f1 /proc/uptime)
int_last_active=$((int_now - int_uptime))

if [ -f "$str_state_dir/last_active" ]; then
    int_saved_last_active=$(cat "$str_state_dir/last_active")
    if [ "$int_saved_last_active" -gt "$int_last_active" ]; then
        int_last_active=$int_saved_last_active
    fi
fi

bool_is_busy=false

if [ -f "$str_cpu_stat" ]; then
    int_cpu_usec=$(awk '/^usage_usec/{print $2}' "$str_cpu_stat")
    if [ -f "$str_cpu_sample" ]; then
        read -r int_previous_time int_previous_cpu_usec < "$str_cpu_sample"
        int_elapsed_seconds=$((int_now - int_previous_time))
        if [ "$int_elapsed_seconds" -gt 0 ]; then
            int_cpu_permille=$(((int_cpu_usec - int_previous_cpu_usec) / int_elapsed_seconds / 1000))
            if [ "$int_cpu_permille" -ge "$int_busy_cpu_permille" ]; then
                bool_is_busy=true
            fi
        fi
    fi
    echo "$int_now $int_cpu_usec" > "$str_cpu_sample"
fi

int_recent_requests=$(journalctl -u 'riberball@*' --since "@$((int_now - int_request_window_seconds))" -o cat | grep -E '"(GET|POST|PUT|DELETE) /api/' | grep -vc '/api/health')
if [ "$int_recent_requests" -gt 0 ]; then
    bool_is_busy=true
fi

if [ "$bool_is_busy" = true ]; then
    int_last_active=$int_now
fi
echo "$int_last_active" > "$str_state_dir/last_active"

int_idle_seconds=$((int_now - int_last_active))
if [ "$int_idle_seconds" -ge "$int_idle_limit_seconds" ]; then
    str_instance_id=$(curl -s -H 'Authorization: Bearer Oracle' http://169.254.169.254/opc/v2/instance/id)
    echo "idle for ${int_idle_seconds}s, stopping instance $str_instance_id"
    /opt/oci-cli/bin/oci compute instance action --auth instance_principal --instance-id "$str_instance_id" --action SOFTSTOP > /dev/null
fi
