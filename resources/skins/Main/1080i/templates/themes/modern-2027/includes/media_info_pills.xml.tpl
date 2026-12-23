{# Measure the three labels in Kodi's current font. Use the widest pill limit that fits the
   whole row. The measuring lists stay offscreen so they continue to follow episode selection.
   Each visible pill's button fits its text. A plain scrolling label keeps overflow text opaque throughout its loop. #}
<control type="group">
    <posx>{{ posx }}</posx>
    <posy>{{ posy|vscale }}</posy>
    {% with source = propref|default("Window.Property") %}
    {% for tier in range(9) %}
    {# Interpolate between full width and three equal pills plus two gaps. #}
    {% with pill_width = (row_width - tier * (row_width + 15) / 12)|int %}
    {% for measure in (True, False) %}
    {% if not measure or tier < 8 %}
    <control type="grouplist"{% if measure %} id="{{ 7800 + tier }}"{% endif %}>
        {% if measure %}
        <posy>-4000</posy>
        {% else %}
        <visible>{% if tier > 0 %}Container({{ 7799 + tier }}).HasNext{% if tier < 8 %} + {% endif %}{% endif %}{% if tier < 8 %}!Container({{ 7800 + tier }}).HasNext{% endif %}</visible>
        {% endif %}
        <width>{{ row_width }}</width>
        <height>{{ vscale(36) }}</height>
        <orientation>horizontal</orientation>
        <align>{% if align_left %}left{% else %}right{% endif %}</align>
        <itemgap>15</itemgap>
        {% for prop, icon, size in (('video.res', 'home/type/show', 22), ('audio', 'media_info_pills/audio', 26), ('subtitles', 'media_info_pills/subtitle', 26)) %}
        {% with top = (36 - size) / 2 %}
        {% with padding = 54 %}

        {% if not measure %}
        <control type="grouplist">
            <visible>!String.IsEmpty({{ source }}({{ prop }}))</visible>
            <width>{{ pill_width }}</width>
            <height>{{ vscale(36) }}</height>
            <orientation>horizontal</orientation>
            <control type="group">
                <width>{{ padding }}</width>
                <height>{{ vscale(36) }}</height>
        {% endif %}
                <control type="button">
                    <visible>!String.IsEmpty({{ source }}({{ prop }}))</visible>
                    <enable>false</enable>
                    <width min="{{ padding + 1 }}" max="{{ pill_width }}">auto</width>
                    <height>{{ vscale(36) }}</height>
                    <font>font8</font>
                    <textoffsetx>{{ padding / 2 }}</textoffsetx>
                    <label>$INFO[{{ source }}({{ prop }})]{% if prop == 'video.res' %}$INFO[{{ source }}(video.rendering), ]{% endif %}</label>
                    <disabledcolor>00000000</disabledcolor>
                    <shadowcolor>00000000</shadowcolor>
                    <texturefocus>-</texturefocus>
                    {% if measure %}
                    <texturenofocus>-</texturenofocus>
                    {% else %}
                    <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.chip)]">script.plex/menu/row-focus-10.png</texturenofocus>
                    {% endif %}
                </control>
        {% if not measure %}
                <control type="button">
                    <visible>!String.IsEmpty({{ source }}({{ prop }}))</visible>
                    <enable>false</enable>
                    <width min="{{ padding + 1 }}" max="{{ pill_width }}">auto</width>
                    <height>{{ vscale(36) }}</height>
                    <font>font8</font>
                    <textoffsetx>{{ padding / 2 }}</textoffsetx>
                    <label>$INFO[{{ source }}({{ prop }})]{% if prop == 'video.res' %}$INFO[{{ source }}(video.rendering), ]{% endif %}</label>
                    <disabledcolor>00000000</disabledcolor>
                    <shadowcolor>00000000</shadowcolor>
                    <texturefocus>-</texturefocus>
                    <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.border)]">script.plex/menu/row-border-10.png</texturenofocus>
                </control>
                <control type="image">
                    <posx>{{ 22 - size / 2 }}</posx>
                    <posy>{{ top|vscale }}</posy>
                    <width>{{ size }}</width>
                    <height>{{ vscale(size) }}</height>
                    <aspectratio>keep</aspectratio>
                    <texture colordiffuse="FFFFFFFF">script.plex/{{ icon }}.png</texture>
                </control>
                <control type="label">
                    <posx>42</posx>
                    <width>{{ pill_width - padding }}</width>
                    <height>{{ vscale(36) }}</height>
                    <font>font8</font>
                    <aligny>center</aligny>
                    <textcolor>F2FFFFFF</textcolor>
                    <scroll>true</scroll>
                    <scrollspeed>35</scrollspeed>
                    <label>$INFO[{{ source }}({{ prop }})]{% if prop == 'video.res' %}$INFO[{{ source }}(video.rendering), ]{% endif %}</label>
                </control>
            </control>
            {# Reserve the glyph width next to the padding so the following pill starts after the rounded edge. #}
            <control type="label">
                <width min="1" max="{{ pill_width - padding }}">auto</width>
                <height>{{ vscale(36) }}</height>
                <font>font8</font>
                <textcolor>00000000</textcolor>
                <shadowcolor>00000000</shadowcolor>
                <label>$INFO[{{ source }}({{ prop }})]{% if prop == 'video.res' %}$INFO[{{ source }}(video.rendering), ]{% endif %}</label>
            </control>
        </control>
        {% endif %}
        {% endwith %}
        {% endwith %}
        {% endfor %}
    </control>
    {% endif %}
    {% endfor %}
    {% endwith %}
    {% endfor %}
    {% endwith %}
</control>
