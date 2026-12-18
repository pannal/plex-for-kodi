# coding=utf-8
from lib import util
from lib.windows.grid_labels import ratingImage


class RatingsMixin(object):
    MAX_RATINGS = 6

    def populateRatings(self, video, ref, hide_ratings=False):
        modern2027 = util.getSetting('theme', util.DEF_THEME) in util.MODERN_2027_THEMES
        keys = ['rating.stars', 'rating', 'rating.image', 'rating2', 'rating2.image']
        if modern2027:
            for i in range(1, self.MAX_RATINGS + 1):
                keys.extend(('ratings.{0}'.format(i), 'ratings.{0}.image'.format(i)))
        ref.setProperties(keys, '')

        if video.userRating:
            stars = str(int(round((video.userRating.asFloat() / 10) * 5)))
            ref.setProperty('rating.stars', stars)

        if hide_ratings:
            return

        if video.TYPE == "movie" and "movies" not in util.getSetting("show_ratings"):
            return

        if (video.TYPE in ("episode", "show", "season") and
                "series" not in util.getSetting("show_ratings")):
            return

        def store(key, value, image):
            if image.startswith('rottentomatoes:'):
                value = '{0}%'.format(int(value.asFloat() * 10))
            ref.setProperty(key, value)
            if image:
                ref.setProperty(key + '.image', ratingImage(image))

        flat = [(video.rating, video.ratingImage), (video.audienceRating, video.audienceRatingImage)]
        for key, (value, image) in zip(('rating', 'rating2'), flat):
            if value:
                store(key, value, image)

        if modern2027:
            def priority(rating):
                source = rating.image.split('://', 1)[0]
                if source == 'imdb':
                    return 0
                if source == 'rottentomatoes':
                    return 1 if rating.type == 'critic' else 2
                return 3 if source == 'themoviedb' else 4

            ratings = sorted((r for r in (getattr(video, 'ratings', None) or []) if r.value), key=priority)
            scores = [(r.value, r.image) for r in ratings] or [(v, img) for v, img in flat if v]
            for i, (value, image) in enumerate(scores[:self.MAX_RATINGS], 1):
                store('ratings.{0}'.format(i), value, image)
