# Records docs/demo.gif. Build the two throwaway machines first, then record:
#   docs/demo/setup.sh /tmp/dkdemo && vhs docs/demo/demo.tape
Output docs/demo.gif

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 16
Set Width 1200
Set Height 760
Set Padding 28
Set Margin 0
Set WindowBar Colorful
Set BorderRadius 10
Set Theme "Catppuccin Mocha"
Set TypingSpeed 40ms

Hide
Type ". /tmp/dkdemo/laptop.sh && clear"
Enter
Sleep 500ms
Show

Type "cat ~/.claude/projects/-work-app/memory/MEMORY.md"
Sleep 400ms
Enter
Sleep 3s

Hide
Type "clear"
Enter
Sleep 300ms
Show

Type "dotkeep sync"
Sleep 400ms
Enter
Wait+Screen@30s /Commit message/
Sleep 1.5s
Enter
Wait+Screen@30s /Up to date/
Sleep 4s

Hide
Type "clear && . /tmp/dkdemo/new-laptop.sh && clear"
Enter
Sleep 500ms
Show

Type "dotkeep init git@github.com:you/dotfiles.git"
Sleep 400ms
Enter
Wait+Screen@60s /Install these/
Sleep 1.5s
Enter
Wait+Screen@60s /Daemon on/
Sleep 3s

Hide
Type "clear"
Enter
Sleep 300ms
Show

Type "cat ~/.claude/projects/-work-app/memory/MEMORY.md"
Sleep 400ms
Enter
Sleep 4s
