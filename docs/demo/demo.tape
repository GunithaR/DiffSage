# The README's demo. From the repository's root, with DiffSage installed in .venv:
#
#     vhs docs/demo/demo.tape
#
# It is a real session: the message is drafted by the model you have set up, so its words
# differ from one recording to the next.

Output docs/demo/demo.gif

Set Shell "bash"
Set FontSize 20
Set Width 1200
Set Height 720
Set Padding 24
# Catppuccin Mocha, shifted to the site's colours.
Set Theme {"name": "DiffSage", "background": "#06292c", "foreground": "#e8f5f1", "cursor": "#ffffd9", "selection": "#516d6e", "black": "#385658", "red": "#ffa2a5", "green": "#b6ff9e", "yellow": "#ffffac", "blue": "#90cff7", "magenta": "#ffdfe4", "cyan": "#9effd2", "white": "#cfdfdb", "brightBlack": "#516d6e", "brightRed": "#ffa2a5", "brightGreen": "#b6ff9e", "brightYellow": "#ffffac", "brightBlue": "#90cff7", "brightMagenta": "#ffdfe4", "brightCyan": "#9effd2", "brightWhite": "#b6c8c5"}
Set TypingSpeed 45ms
Set WaitTimeout 60s

Hide
# Without this, the prompt of the shell that runs vhs shows up in the recording.
Type `export PS1='$ '`
Enter
Type "export PATH=$PWD/.venv/bin:$PATH && sh docs/demo/setup.sh && cd /tmp/diffsage-demo/shop && clear"
Enter
Sleep 2s
Show

Type "diffsage hooks install"
Enter
Sleep 3s

Type "git commit -m 'fixed stuff'"
Enter
Sleep 5s

Type "clear"
Enter
Type "diffsage commit"
Enter
# The question under the draft.
Wait+Screen /Regenerate/
Sleep 7s
Type "y"
Enter
Sleep 3s

Type "git log --oneline"
Enter
Sleep 4s
