{# The music screens' seekbar: a masked track, an invisible focus button (500), two <reveal> progress controls for the
   played portion (unfocused / focused) and the scrubber, in a group at the bar's x on the bottom edge. The bar's own
   recipe and reasoning are in script-plex-music_player.xml.tpl and script-plex-music_current_playlist.xml.tpl.
   Parameters: x (the bar's left edge), width (1152 or 1536: the seekbar-mask-<width>.png it is masked with),
   scrubber_id (the scrubber's control id, set from Python), scrubber_note (optional, a comment before the scrubber),
   onup (optional, where Up from the bar goes). #}
<control type="group">
    <posx>{{ x }}</posx>
    <posy>{{ vscale(140) }}r</posy>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ width }}</width>
        <height>{{ vscale(8) }}</height>
        <texture>script.plex/masks/seekbar-mask-{{ width }}.png</texture>
        <colordiffuse>40FFFFFF</colordiffuse>
    </control>
    <control type="button" id="500">
        <enable>Player.HasAudio</enable>
        <hitrect x="0" y="-19" w="{{ width }}" h="48" />
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ width }}</width>
        <height>{{ vscale(8) }}</height>
        <ondown>400</ondown>
        {% if onup %}<onup>{{ onup }}</onup>{% endif %}
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <label> </label>
    </control>
    <control type="progress">
        <visible>!Control.HasFocus(500)</visible>
        <description>Progressbar</description>
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ width }}</width>
        <height>{{ vscale(8) }}</height>
        <reveal>true</reveal>
        <texturebg>script.plex/transparent-6px.png</texturebg>
        <lefttexture>-</lefttexture>
        <midtexture diffuse="script.plex/masks/seekbar-mask-{{ width }}.png">script.plex/white-square-6px.png</midtexture>
        <righttexture>-</righttexture>
        <overlaytexture>-</overlaytexture>
        <colordiffuse>FFE5A00D</colordiffuse>
        <info>Player.Progress</info>
    </control>
    <control type="progress">
        <visible>Control.HasFocus(500)</visible>
        <description>Progressbar</description>
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ width }}</width>
        <height>{{ vscale(8) }}</height>
        <reveal>true</reveal>
        <texturebg>script.plex/transparent-6px.png</texturebg>
        <lefttexture>-</lefttexture>
        <midtexture diffuse="script.plex/masks/seekbar-mask-{{ width }}.png">script.plex/white-square-6px.png</midtexture>
        <righttexture>-</righttexture>
        <overlaytexture>-</overlaytexture>
        <colordiffuse>FFAC5B00</colordiffuse>
        <info>Player.Progress</info>
    </control>
    {% if scrubber_note %}<!-- {{ scrubber_note }} -->{% endif %}
    <control type="progress" id="{{ scrubber_id }}">
        <visible>Control.HasFocus(500)</visible>
        <animation effect="fade" time="100" delay="100" end="100">Visible</animation>
        <description>Scrubber</description>
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ width }}</width>
        <height>{{ vscale(8) }}</height>
        <reveal>true</reveal>
        <texturebg>script.plex/transparent-6px.png</texturebg>
        <lefttexture>-</lefttexture>
        <midtexture diffuse="script.plex/masks/seekbar-mask-{{ width }}.png">script.plex/white-square-6px.png</midtexture>
        <righttexture>-</righttexture>
        <overlaytexture>-</overlaytexture>
        <colordiffuse>FFE5A00D</colordiffuse>
    </control>
</control>