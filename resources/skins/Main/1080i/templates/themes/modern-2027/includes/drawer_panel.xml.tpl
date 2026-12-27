{# Full-height right-edge translucent slide-out drawer chrome (File info & Summary popups).
   Placed inside the drawer's outer <control type="group" id="200"> at (1280, 0), 640x1080. #}
    <visible>!String.IsEmpty(Window.Property(initialized))</visible>
    {% if core.panel_crossfade %}
    <animation effect="slide" start="640,0" end="0,0" time="180" tween="cubic" easing="out">Visible</animation>
    <animation effect="slide" start="0,0" end="640,0" time="150">WindowClose</animation>
    {% endif %}
    <posx>1280</posx>
    <posy>0</posy>
    <width>640</width>
    <height>1080</height>
    <control type="image">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>720</width>
        <height>{{ vscale(1160) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>640</width>
        <height>1080</height>
        <texture>script.plex/white-square.png</texture>
        <colordiffuse>$INFO[Window(10000).Property(script.plex.menu.surface)]</colordiffuse>
    </control>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>1</width>
        <height>1080</height>
        <texture>script.plex/white-square.png</texture>
        <colordiffuse>$INFO[Window(10000).Property(script.plex.menu.border)]</colordiffuse>
    </control>
