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
run
