{# A review card's source icon, name and score/label, in the group the card's text sits in. #}
    <control type="group">
        <posx>-10</posx>
        <posy>0</posy>
        <control type="image">
            <posx>10</posx>
            <posy>{{ vscale(-5) }}</posy>
            <width>70</width>
            <height>{{ vscale(70) }}</height>
            <texture>script.plex/reviews/$INFO[ListItem.Thumb].png</texture>
        </control>
        <control type="label">
            <scroll>false</scroll>
            <posx>90</posx>
            <posy>0</posy>
            <width>400</width>
            <height>{{ vscale(30) }}</height>
            <font>font10</font>
            <align>left</align>
            <textcolor>DDFFFFFF</textcolor>
            <label>$INFO[ListItem.Label]</label>
        </control>
        <control type="label">
            <scroll>false</scroll>
            <posx>90</posx>
            <posy>{{ vscale(30) }}</posy>
            <width>400</width>
            <height>{{ vscale(30) }}</height>
            <font>font10</font>
            <align>left</align>
            <textcolor>66FFFFFF</textcolor>
            <label>$INFO[ListItem.Label2]</label>
        </control>
    </control>
