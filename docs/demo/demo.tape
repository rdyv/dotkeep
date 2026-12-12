# Records docs/demo.gif. Build the throwaway machine first, then record:
#   docs/demo/setup.sh /tmp/dkdemo && vhs docs/demo/demo.tape
Output docs/demo.gif

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 18
Set Width 1200
Set Height 640
Set Padding 28
Set Margin 0
Set WindowBar Colorful
Set BorderRadius 10
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms

Hide
Type ". /tmp/dkdemo/env.sh && clear"
Enter
Sleep 500ms
Show

Type "dotkeep init"
Sleep 400ms
Enter
Sleep 2s
Enter
Sleep 3.5s

Hide
Type "clear"
Enter
Show

Type "dotkeep sync"
Sleep 400ms
Enter
Sleep 4s
Enter
Sleep 4s

Hide
Type "clear"
Enter
Show

Type "dotkeep status"
Sleep 400ms
Enter
Sleep 5s
