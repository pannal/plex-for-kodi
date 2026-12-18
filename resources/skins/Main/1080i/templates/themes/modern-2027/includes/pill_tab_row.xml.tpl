{# A row of pill buttons (910+) for the entries i of a window property group: pill_prop is the property prefix (<prop>.<i>.label), pill_count how many, pill_visible the row's visibility, pill_audio_up lets Up reach the audio widget (204). #}
<control type="grouplist" id="910">
    <visible>{{ pill_visible }}</visible>
    <posx>61</posx>
    <posy>{{ vscale(70) }}</posy>
    <width>1694</width>
    <height>{{ vscale(60) }}</height>
    <orientation>horizontal</orientation>
    <align>left</align>
    <itemgap>3</itemgap>
    <usecontrolcoords>true</usecontrolcoords>
    <onleft>9000</onleft>
    <onright>noop</onright>
    {% if pill_audio_up %}<onup condition="Player.HasAudio + String.IsEmpty(Window(10000).Property(script.plex.theme_playing))">204</onup>{% endif %}
    <onup>noop</onup>
    <ondown>101</ondown>
    {% for i in range(pill_count) %}
    <control type="button" id="{{ 911 + i }}">
        <visible>!String.IsEmpty(Window.Property({{ pill_prop }}.{{ i }}.label))</visible>
        {% include "includes/pill_button_look.xml.tpl" %}
        <label>$INFO[Window.Property({{ pill_prop }}.{{ i }}.label)]</label>
    </control>
    {% endfor %}
</control>