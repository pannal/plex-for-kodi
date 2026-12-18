{# Measure the three labels in Kodi's current font. Use the widest pill limit that fits the
   whole row. The measuring lists stay offscreen so they continue to follow episode selection.
   Each visible pill's button fits its text. A plain scrolling label keeps overflow text opaque throughout its loop. #}
<control type="group">
    <posx>{{ posx }}</posx>
    <posy>{{ posy|vscale }}</posy>
    {% if propref %}
    <animation effect="slide" end="-220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    {% endif %}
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
        {% for prop, inset, icon in (('video.res', 12, ''), ('audio', 34, 'audio'), ('subtitles', 34, 'subtitle')) %}
        {% with padding = inset + 12 %}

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
                    <texturenofocus border="10" colordiffuse="E60A0F0D">{% if measure %}-{% else %}script.plex/white-square-rounded.png{% endif %}</texturenofocus>
                </control>
        {% if not measure %}
                {% if icon %}
                <control type="image">
                    <posx>12</posx>
                    <posy>{{ vscale(10) }}</posy>
                    <width>16</width>
                    <height>{{ vscale(16) }}</height>
                    <texture colordiffuse="DDFFFFFF">script.plex/media_info_pills/{{ icon }}.png</texture>
                </control>
                {% endif %}
                <control type="label">
                    <posx>{{ inset }}</posx>
                    <width>{{ pill_width - padding }}</width>
                    <height>{{ vscale(36) }}</height>
                    <font>font8</font>
                    <aligny>center</aligny>
                    <textcolor>DDFFFFFF</textcolor>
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
        {% endfor %}
    </control>
    {% endif %}
    {% endfor %}
    {% endwith %}
    {% endfor %}
    {% endwith %}
</control>
