#ifndef APPWINDOW_H
#define APPWINDOW_H

class AuthDialog;
class MainUI;

// Builds the main window for the account that just signed in to `auth`: every tab,
// the connections that keep them showing the real balance, and Sign out, which
// returns to `auth`. The window deletes itself when closed.
MainUI *openMainWindow(AuthDialog &auth);

#endif // APPWINDOW_H
