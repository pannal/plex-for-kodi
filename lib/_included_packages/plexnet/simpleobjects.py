import copy

class Res(tuple):
    def __str__(self):
        return '{0}x{1}'.format(*self[:2])

    @classmethod
    def fromString(cls, res_string):
        try:
            return cls([int(n) for n in res_string.split('x')])
        except:
            return None


class AttributeDict(dict):
    def __getattr__(self, attr):
        if attr.startswith('__') and attr.endswith('__'):
            raise AttributeError(attr)
        return self.get(attr)

    def __setattr__(self, attr, value):
        self[attr] = value

    def __repr__(self):
        return '<{0}:{1}:{2}>'.format(self.__class__.__name__, self.id, self.get('title', 'None').encode('utf8'))

    def __copy__(self):
        return AttributeDict(super(AttributeDict, self).copy())

    def copy(self):
        return AttributeDict(copy.deepcopy(super(AttributeDict, self).copy()))
