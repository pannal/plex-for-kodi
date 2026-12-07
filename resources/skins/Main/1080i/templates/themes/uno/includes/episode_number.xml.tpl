<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
    <posx>0</posx>
    {# List layouts support images and labels. Choose a width by digit count while keeping the Home badge height. #}
    {% for threshold, ceiling, width in ((0,9,32),(9,99,40),(99,999,50),(999,9999,60),(9999,0,96)) %}
    <control type="group">
        <visible>{% if threshold %}Integer.IsGreater(ListItem.Property(episode.number),{{ threshold }}){% if ceiling %} + {% endif %}{% endif %}{% if ceiling %}!Integer.IsGreater(ListItem.Property(episode.number),{{ ceiling }}){% endif %}</visible>
        <control type="image">
            <width>{{ width }}</width><height>{{ vscale(32) }}</height>
            <texture flipx="true">script.plex/masks/badge-mask-tr.png</texture>
            <colordiffuse>{{ indicators.watched_bg|default("CC000000") }}</colordiffuse>
        </control>
        <control type="label">
            <posx>{{ 0 - width / 2 }}</posx><posy>{{ vscale(-8) }}</posy>
            <width>{{ width * 2 }}</width><height>{{ vscale(48) }}</height>
            <animation effect="zoom" start="45" end="45" time="0" center="auto" condition="true">Conditional</animation>
            <font>font32_title</font><align>center</align><aligny>center</aligny>
            <textcolor>{{ indicators.textcolor|default("FFFFFFFF") }}</textcolor>
            <label>$INFO[ListItem.Property(episode.number)]</label>
        </control>
    </control>
    {% endfor %}
</control>
