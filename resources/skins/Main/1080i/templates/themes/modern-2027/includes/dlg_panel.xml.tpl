{# The drop shadow and the rounded F2111111 panel of the Summary and File info popups: 640x876 from the group's origin,
   the shadow 40 past it all round. Parameter: note (optional, a comment kept inside the panel's image). #}
    <control type="image">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>720</width>
        <height>{{ vscale(956) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>640</width>
        <height>{{ vscale(876) }}</height>
        <texture border="10">script.plex/white-square-rounded.png</texture>
        {% if note %}<!-- {{ note }} -->{% endif %}
        <colordiffuse>F2111111</colordiffuse>
    </control>