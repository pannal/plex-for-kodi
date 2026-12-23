{# Shared filter/sort header buttons for library.xml.tpl, library_posters.xml.tpl,
   script-plex-squares.xml.tpl and script-plex-listview-square.xml.tpl.
   Params:
     mode           - "posters", "squares", or "base" (default "squares")
     hide_playlists - True in script-plex-squares.xml.tpl to hide filter/sort buttons for playlists -#}
    <control type="button" id="311">
        {% if mode == "posters" %}<visible>!String.IsEqual(Window.Property(media.itemType),folder)</visible>{% elif hide_playlists %}<visible>!String.IsEqual(Window.Property(media),playlists)</visible>{% endif %}
        <enable>false</enable>
        <width max="300">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>{% if mode == "posters" %}font10{% else %}font12{% endif %}</font>
        <textcolor>{% if mode == "posters" %}A0FFFFFF{% else %}FFFFFFFF{% endif %}</textcolor>
        <focusedcolor>{% if mode == "posters" %}A0FFFFFF{% else %}FFFFFFFF{% endif %}</focusedcolor>
        <disabledcolor>{% if mode == "posters" %}A0FFFFFF{% else %}FFFFFFFF{% endif %}</disabledcolor>
        <align>center</align>
        <aligny>center</aligny>
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <textoffsetx>0</textoffsetx>
        <textoffsety>0</textoffsety>
        <label>[CAPITALIZE]$INFO[Window.Property(filter2.display)][/CAPITALIZE]</label>
    </control>
    <control type="button" id="211">
        {% if mode == "posters" %}<visible>!String.IsEqual(Window.Property(media.itemType),folder)</visible>{% elif hide_playlists %}<visible>!String.IsEqual(Window.Property(media),playlists)</visible>{% endif %}
        <width max="{% if mode == "posters" %}400{% else %}500{% endif %}">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>{% if mode == "posters" %}font10{% else %}font12{% endif %}</font>
        <textcolor>FFFFFFFF</textcolor>
        <focusedcolor>{% if mode == "base" %}FF000000{% else %}FFFFFFFF{% endif %}</focusedcolor>
        <align>center</align>
        <aligny>center</aligny>
        {% if mode == "base" %}<texturefocus colordiffuse="FFE5A00D" border="10">script.plex/white-square-rounded.png</texturefocus>{% else %}<texturefocus colordiffuse="$INFO[Window(10000).Property(script.plex.menu.trigger)]" border="12">script.plex/menu/row-focus-10.png</texturefocus>{% endif %}
        <texturenofocus>-</texturenofocus>
        <textoffsetx>20</textoffsetx>
        <textoffsety>0</textoffsety>
        <label>[CAPITALIZE]$INFO[Window.Property(filter1.display)][/CAPITALIZE]</label>
    </control>
    <control type="button" id="310">
        {% if mode == "posters" %}<visible>String.IsEqual(Window.Property(subDir),1) | ![String.IsEqual(Window.Property(media),show) | String.IsEqual(Window.Property(media),movie) | String.IsEqual(Window.Property(media),movies_shows)]</visible>{% else %}<visible>!String.IsEqual(Window.Property(media),artist){% if hide_playlists %} + !String.IsEqual(Window.Property(media),playlists){% endif %}</visible>{% endif %}
        <enable>false</enable>
        <width max="300">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>{% if mode == "posters" %}font10{% else %}font12{% endif %}</font>
        <textcolor>FFFFFFFF</textcolor>
        <focusedcolor>FFFFFFFF</focusedcolor>
        <disabledcolor>FFFFFFFF</disabledcolor>
        <align>center</align>
        <aligny>center</aligny>
        <texturenofocus>-</texturenofocus>
        <textoffsetx>20</textoffsetx>
        <textoffsety>0</textoffsety>
        <label>[CAPITALIZE]$INFO[Window.Property(media.type)][/CAPITALIZE]</label>
    </control>
    <control type="button" id="312">
        {% if mode == "posters" %}<visible>!String.IsEqual(Window.Property(subDir),1) + [String.IsEqual(Window.Property(media),show) | String.IsEqual(Window.Property(media),movie) | String.IsEqual(Window.Property(media),movies_shows)]</visible>{% else %}<visible>String.IsEqual(Window.Property(media),artist)</visible>{% endif %}
        <width max="300">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>{% if mode == "posters" %}font10{% else %}font12{% endif %}</font>
        <textcolor>FFFFFFFF</textcolor>
        <focusedcolor>{% if mode == "base" %}FF000000{% else %}FFFFFFFF{% endif %}</focusedcolor>
        <disabledcolor>FFFFFFFF</disabledcolor>
        <align>center</align>
        <aligny>center</aligny>
        {% if mode == "base" %}<texturefocus colordiffuse="FFE5A00D" border="10">script.plex/white-square-rounded.png</texturefocus>{% else %}<texturefocus colordiffuse="$INFO[Window(10000).Property(script.plex.menu.trigger)]" border="12">script.plex/menu/row-focus-10.png</texturefocus>{% endif %}
        <texturenofocus>-</texturenofocus>
        <textoffsetx>20</textoffsetx>
        <textoffsety>0</textoffsety>
        <label>[CAPITALIZE]$INFO[Window.Property(media.type)][/CAPITALIZE]</label>
    </control>
{% if mode != "base" %}
    <control type="button" id="314">
        {% if mode == "posters" %}<visible>!String.IsEqual(Window.Property(media.itemType),folder)</visible>{% elif hide_playlists %}<visible>!String.IsEqual(Window.Property(media),playlists)</visible>{% endif %}
        <enable>false</enable>
        <width max="60">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>{% if mode == "posters" %}font10{% else %}font12{% endif %}</font>
        <textcolor>gray</textcolor>
        <disabledcolor>gray</disabledcolor>
        <align>center</align>
        <aligny>center</aligny>
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <textoffsetx>0</textoffsetx>
        <textoffsety>0</textoffsety>
        <label>$ADDON[{{ core.addon_id }} 35052]</label>
    </control>
    <control type="button" id="215">
        {% if mode == "posters" %}<visible>!String.IsEqual(Window.Property(media.itemType),folder)</visible>{% elif hide_playlists %}<visible>!String.IsEqual(Window.Property(media),playlists)</visible>{% endif %}
        <enable>false</enable>
        <width>15</width>
        <height>{{ vscale(65) }}</height>
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
    </control>
{% endif %}
    <control type="button" id="212">
        <visible>{% if mode == "posters" %}!String.IsEqual(Window.Property(media.itemType),folder) + {% elif hide_playlists %}!String.IsEqual(Window.Property(media),playlists) + {% endif %}!String.IsEqual(Window.Property(sort.icon),desc)</visible>
        <enable>false</enable>
        <width>30</width>
        <height>{{ vscale(65) }}</height>
        <texturefocus>-</texturefocus>
        <texturenofocus>script.plex/indicators/sort-asc.png</texturenofocus>
    </control>
    <control type="button" id="213">
        <visible>{% if mode == "posters" %}!String.IsEqual(Window.Property(media.itemType),folder) + {% elif hide_playlists %}!String.IsEqual(Window.Property(media),playlists) + {% endif %}String.IsEqual(Window.Property(sort.icon),desc)</visible>
        <enable>false</enable>
        <width>30</width>
        <height>{{ vscale(65) }}</height>
        <texturefocus>-</texturefocus>
        <texturenofocus>script.plex/indicators/sort-desc.png</texturenofocus>
    </control>
    <control type="button" id="210">
        {% if mode == "posters" %}<visible>!String.IsEqual(Window.Property(media.itemType),folder)</visible>{% elif hide_playlists %}<visible>!String.IsEqual(Window.Property(media),playlists)</visible>{% endif %}
        <onright>301</onright>
        <width max="300">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>{% if mode == "posters" %}font10{% else %}font12{% endif %}</font>
        <textcolor>FFFFFFFF</textcolor>
        <focusedcolor>{% if mode == "base" %}FF000000{% else %}FFFFFFFF{% endif %}</focusedcolor>
        <align>center</align>
        <aligny>center</aligny>
        {% if mode == "base" %}<texturefocus colordiffuse="FFE5A00D" border="10">script.plex/white-square-rounded.png</texturefocus>{% else %}<texturefocus colordiffuse="$INFO[Window(10000).Property(script.plex.menu.trigger)]" border="12">script.plex/menu/row-focus-10.png</texturefocus>{% endif %}
        <texturenofocus>-</texturenofocus>
        <textoffsetx>20</textoffsetx>
        <textoffsety>0</textoffsety>
        <label>[CAPITALIZE]$INFO[Window.Property(sort.display)][/CAPITALIZE]</label>
    </control>
{% if mode != "base" %}
    <control type="button" id="313">
        {% if hide_playlists %}<visible>!String.IsEqual(Window.Property(media),playlists)</visible>{% endif %}
        <enable>false</enable>
        <onright>301</onright>
        <width max="400">auto</width>
        <height>{{ vscale(65) }}</height>
        <font>font10</font>
        <textcolor>gray</textcolor>
        <disabledcolor>gray</disabledcolor>
        <align>left</align>
        <aligny>center</aligny>
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <label>($INFO[Window.Property(items.count)] [LOWERCASE]$INFO[Window.Property(media.type)][/LOWERCASE])</label>
    </control>
{% endif %}
