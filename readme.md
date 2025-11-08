# Trayserver

A multi-purpose daily helper for Windows.

The application lives in your system tray, and bundles a few features (called modules) into a single tiny app:

- show the current desktop number (desktop 1, 2, etc.) 
- keep the screen awake (doubleclicking the icon)
- a counter (increase by 1 with a middle click on the icon)
- a web server (serving files on localhost), including TiddlyWikis
- the same web server, allowing counting/keeping awake/etc. via URL calls
- calling system commands via that web server
- HTML templates (pass in parameters, let them be filled into a template file and be served as a web page)
- an energy theme switcher, that every 10 min tickles my laptop's energy settings and thereby prevents it's fans going on, keeping my desk silent

The server is configured by an extensive config file, allowing to disable whatever you don't need, and configure each module.



# Installation

- copy all Python files to a folder of your choice
- create a sample config: `trayserver.pyw --configfile trayserver.cfg --sampleconfig`
- configure your trayserver instance accordingly (i.e. edit your config)
- run `trayserver.pyw`
- make sure Windows shows the tray icons



# The Modules in Detail

## Web Routes

The integrated web server can serve whole directories via a localhost URL.

All you need to configure is the folder on your disk, and the web route to serve it on, e.g. adding this to your config:

```
[General]
Host = localhost
Port = 80

[Webserver Routes]
wikis/somesubdir = ~/myTiddlyWikis
```

...will serve the content of `~/myTiddlyWikis` under `http://localhost/wikis/somesubdir`.

All routes include very basic WebDav functionality, just enough to allow TiddlyWikis to save properly.
Also, all routes allow `index.html` to be present, and would show the directory content if that file was not found.


## Runner

This will allow running applications from any local website (e.g. any of your TiddlyWikis).
Use with care, and make sure your network is configured in a way that does not allow externals to access your localhost, or expect funky results if someone finds out.

First off, you will need the server configured, e.g.

```
[General]
Host = localhost
Port = 80
```

You can now configure a few applications, that are called once a specific URL is called, e.g. configuring this:

```
[Runner]
calculator = C:\Program Files (x86)\Windows 8 Calculator\calc.exe
shutdown_in = shutdown;-s -f -t {{seconds}}
```

...would allow these calls:

- to call the calculator: `http://localhost/trayserver/runner/calculator`
- to shutdown your system in 10 minutes: `http://localhost/trayserver/runner/shutdown_in/600`

If you replace the `/runner/` path with `/runlink/`, the response page will auto-close after 10 seconds.
Use that where you cannot integrate REST-/XHR-calls and don't want browser-pages to stay open. 


## KeepAwake

This module tells Windows that it shall not go standby. It comes in 2 modes:

- just announce to Windows to keep the screen alive
- above, plus sending a keystroke every now and then to make sure idle detection does not cause anything unwanted to happen

For most cases, normal keepawake should be enough.
If you end up in situations where idle processes kick in unwantedly (background updates, away status detection of collaboration software, whatever), use the tickler.
This would send a keystroke of an unmapped key to the system every N seconds (configurable in the config), and hopefully tell Windows that you are not idling.

If the web server is configured, the link `http://localhost[:port]/trayserver/keepawake` is available to toggle keeping awake.

Otherwise the screen tray icon can be double-clicked, and turns yellow (=with tickling) or green (without) if active. 


## Counter

Just a counter. Use for whatever you like to track throughout the day.

If the web server is configured, the links `http://localhost[:port]/trayserver/count_plus` and `…count_minus` are available.

Otherwise a middle button click on the counter tray icon would increase by one, right button opens the context menu where you can in-/decrease the counter.


## Desktop Watcher

Nothing to configure here, it just shows the number of the currently shown desktop.

There is some delay to the display, as the value needs to be polled.

Also, this may break in future Windows versions, and won't work in old Windows versions either, as the interface
we are using to query the desktop number unfortunately gets changed a lot recently.

I only have the lates Win11, hence I only support this, but it should not be difficult to adapt if needed.


## Denoiser

I'm not sure if that works for other PCs, too, but I figured it may help someone somewhere, too.

The Denoiser switches the PCs power scheme from "Low" to "Standard", and back immediately, every 10 minutes.
I have discovered that this stops my Laptop's fans to spin up, causing it to be silent all day long (unless under load).

If it does not work out of the box right away, it may be simple to adapt this to other PCs as well, but that surely needs some experimentation.


## ToDo Fetcher

A bit of a special for my environment, but maybe interesting as basis for your own work.
This one fetches data from Redmine Ticket system, and/or Trello, runs the result through a template,
and provides the result as a HTML page (`…/trayserver/todo`) – I used that to integrate a tasks overview into a TiddlyWiki.

The call is debounced, so Redmine/Trello are not bothered too frequently.


## HTML Templates

Even more of a special for my environment.

I found myself in a situation where I needed to generate websites with almost the same content but some parameters different, for testing purposes.
So, using a template, which generates the frame for my websites, and parameters which I could stuff in as URL paths, I could generate links to different test environments.

Simple example. You could create a template like so:

```
<html>
  <head>
    <title>My Test page for {{title}}</title>
  </head>
  <body>
    <h1>My Test page for {{title}}</h1>
    <br/>
    <p>Hello {{name}}</p>
  </body>
</html>
``` 

You might want to generate a sample config for the templating engine by calling `trayserver.pyw --configfile htmltemplates.cfg --samplehtmlconfig`.

There, you set:

- where to find the HTML template (the one in my example above)
- the base URL for your template, e.g. `templating/testpage1`
- how to treat each parameter (is it required? pass-through or map to some enum? ...)
- some static replaces (think of it as constants that seldom change)

Then, you can call `http://localhost[:port]/templating/testpage1/param1/param2` and the template is filled with data.


# Disclaimer

This is not commercial grade software, it does not even pretend to be. Use with care and thought, or just as basis for your own project.
You are solely responsible for what happens when you run this tool, so make sure you know what you're doing.
This tool was created as a private free-time project, and may cause issues, is probably not well optimized, etc.
Do not expect commercial grade support.
