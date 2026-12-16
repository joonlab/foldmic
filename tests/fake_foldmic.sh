#!/bin/bash
# 테스트용 가짜 foldmic. 진짜 마이크·adb·SwitchAudioSource 를 건드리지 않는다.
# FAKE_MODE: ok(기본) | garbage(status 가 JSON 이 아님) | slow(status 가 오래 걸림) | fail(on 실패)
#            slow_on(on 이 오래 걸림) | fail_off(off 실패)
ST=$HOME/.local/state/foldmic; mkdir -p "$ST"
echo "$* via_agent=${FOLDMIC_VIA_AGENT:-}" >>"$ST/fake-calls"
case "$1" in
  status)
    case "${FAKE_MODE:-ok}" in
      garbage) echo "SwitchAudioSource: command not found"; exit 127;;
      slow) sleep 5;;
    esac
    b=off; [ -f "$ST/bridge.pid" ] && kill -0 "$(cat "$ST/bridge.pid")" 2>/dev/null && b=on
    echo "{\"host\":\"fake\",\"input\":\"Built-in\",\"bridge\":\"$b\",\"fold\":false}";;
  on)
    [ "${FAKE_MODE:-ok}" = fail ] && { echo "✗ 폰 연결 실패"; exit 1; }
    [ "${FAKE_MODE:-ok}" = slow_on ] && { sleep 5; exit 0; }
    sleep 300 >/dev/null 2>&1 &
    echo $! >"$ST/bridge.pid"; echo "✓ on";;
  off)
    [ "${FAKE_MODE:-ok}" = fail_off ] && { echo "✗ 끄기 실패"; exit 1; }
    p=$(cat "$ST/bridge.pid" 2>/dev/null); [ -n "$p" ] && kill "$p" 2>/dev/null
    rm -f "$ST/bridge.pid"; echo "✓ off";;
esac
