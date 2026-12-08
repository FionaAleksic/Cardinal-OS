# Start setup only on the local live-image login console, never over SSH or on installed systems.
if [ "$(id -un)" = user ] && [ -z "${SSH_CONNECTION:-}" ] && [ -t 0 ] && [ -t 1 ] &&
   [ "$(tty 2>/dev/null)" = /dev/tty1 ] && [ -r /proc/cmdline ] &&
   grep -Eq '(^|[[:space:]])boot=live([[:space:]]|$)' /proc/cmdline &&
   [ -z "${CARDINAL_CONSOLE_STARTED:-}" ]; then
    CARDINAL_CONSOLE_STARTED=1
    export CARDINAL_CONSOLE_STARTED
    if [ ! -e /etc/cardinal/management-interface ]; then
        sudo /usr/local/bin/cardinal-management setup
    fi
    if [ -e /etc/cardinal/management-interface ] && ! sudo test -e /etc/cardinal/web-auth/credentials.json; then
        sudo /usr/local/bin/cardinal-management auth-setup
    fi
    /usr/local/bin/cardinal-console menu
fi
