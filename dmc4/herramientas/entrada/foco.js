const ws = workspace.windowList();
for (let i = 0; i < ws.length; i++) {
  if (ws[i].caption.indexOf("DEVIL MAY CRY") >= 0) { workspace.activeWindow = ws[i]; print("foco: " + ws[i].caption); }
}
