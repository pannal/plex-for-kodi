{# A two-line message centred on screen: a bold title (message_title, a string id) over a grey line
   (message_text). message_text_bold wraps the second line in [B] as well. #}
<control type="group">
    <visible>{{ message_visible }}</visible>
    <posx>0</posx>
    <posy>{{ vscale(465) }}</posy>
    <control type="label">
        <scroll>false</scroll>
        <posx>60</posx>
        <posy>0</posy>
        <width>1800</width>
        <height>{{ vscale(35) }}</height>
        <font>font13</font>
        <align>center</align>
        <textcolor>FFFFFFFF</textcolor>
        <label>[B]$ADDON[{{ core.addon_id }} {{ message_title }}][/B]</label>
    </control>
    <control type="label">
        <scroll>false</scroll>
        <posx>60</posx>
        <posy>{{ vscale(60) }}</posy>
        <width>1800</width>
        <height>{{ vscale(35) }}</height>
        <font>font13</font>
        <align>center</align>
        <textcolor>FFCCCCCC</textcolor>
        <label>{% if message_text_bold %}[B]{% endif %}$ADDON[{{ core.addon_id }} {{ message_text }}]{% if message_text_bold %}[/B]{% endif %}</label>
    </control>
</control>
