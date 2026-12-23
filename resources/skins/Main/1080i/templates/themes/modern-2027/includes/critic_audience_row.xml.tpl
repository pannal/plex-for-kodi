<control type="grouplist"{% if ratings_id %} id="{{ ratings_id }}"{% endif %}>
    <visible>{% for i in range(1, 7) %}{% if i > 1 %}| {% endif %}!String.IsEmpty({{ source }}(ratings.{{ i }})){% endfor %}| !String.IsEmpty({{ source }}(rating.stars))</visible>
    <posx>{{ x }}</posx>
    <posy>{{ vscale(y) }}</posy>
    {% if logo_shift %}
    <animation effect="slide" end="0,{{ vscale(logo_shift) }}" time="0" condition="!String.IsEmpty(Window.Property(clear.logo))">Conditional</animation>
    {% endif %}
    <width>708</width>
    <height>{{ vscale(32) }}</height>
    <align>left</align>
    <itemgap>5</itemgap>
    <orientation>horizontal</orientation>
    <usecontrolcoords>true</usecontrolcoords>
    {% for i in range(1, 7) %}
    <control type="grouplist">
        <visible>!String.IsEmpty({{ source }}(ratings.{{ i }}))</visible>
        <orientation>horizontal</orientation>
        <itemgap>7</itemgap>
        <width>145</width>
        <height>{{ vscale(32) }}</height>
        <control type="image">
            <posx>0</posx>
            <posy>1</posy>
            <width>40</width>
            <height>{{ vscale(30) }}</height>
            <texture fallback="script.plex/ratings/other/image.rating.png">$INFO[{{ source }}(ratings.{{ i }}.image)]</texture>
            <aspectratio align="right">keep</aspectratio>
        </control>
        <control type="label">
            <posy>1</posy>
            <width min="1" max="98">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font8</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFD2CCCE</textcolor>
            <label>$INFO[{{ source }}(ratings.{{ i }})]</label>
        </control>
    </control>
    {% endfor %}
    <control type="image">
        <visible>!String.IsEmpty({{ source }}(rating.stars))</visible>
        <posy>{{ vscale(6) }}</posy>
        <width>134</width>
        <height>{{ vscale(22) }}</height>
        <texture>script.plex/stars/$INFO[{{ source }}(rating.stars)].png</texture>
    </control>
</control>
