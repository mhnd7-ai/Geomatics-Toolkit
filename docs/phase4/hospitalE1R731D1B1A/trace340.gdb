set pagination off
set disable-randomization off
set print thread-events off
handle SIGPIPE nostop noprint pass
catch signal SIGSEGV SIGABRT
commands
info threads
thread apply all bt 25
continue
end
# Debian amd64 3.40.6 only. Check the ELF digest and offsets before use.
catch load libqgis_core
run
disable 2
set $base = (long)&_ZN14QgsTaskManagerD0Ev - 0x11ecc70
x/i $base+0xa72b10
break *($base+0xa70800)
commands
silent
printf "AUTH_DTOR thread=%d storage=%p\n", $_thread, $rdi
continue
end
break *($base+0xa72b10)
commands
silent
printf "FINISHED_LOCK thread=%d storage=%p mutex=%p\n", $_thread, $rax, $rdi
continue
end
break *($base+0x11ec750)
commands
silent
printf "TASK_MANAGER_DTOR thread=%d manager=%p\n", $_thread, $rdi
continue
end
continue
