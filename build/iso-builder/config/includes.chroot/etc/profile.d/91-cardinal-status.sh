# Local console only, not remote shell or automation.
if [ -t 0 ] && [ -t 1 ] && [ -z "${SSH_CONNECTION:-}" ] && [ "$(tty 2>/dev/null)" = /dev/tty1 ] && [ -r /run/cardinal-console/status.issue ]; then
    cat /run/cardinal-console/status.issue
fi
