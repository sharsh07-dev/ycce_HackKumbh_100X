/**
 * Official React-safe DOM patch for Google Translate Element.
 * Google Translate wraps text nodes in `<font>` tags inside React roots; without this guard,
 * React throws `NotFoundError: removeChild / insertBefore` when navigating between views.
 */
export function installGoogleTranslateDomPatch() {
  if (typeof Node !== 'function' || !Node.prototype) return;

  const origRemoveChild = Node.prototype.removeChild;
  Node.prototype.removeChild = function <T extends Node>(child: T): T {
    if (child && child.parentNode !== this) {
      return child;
    }
    return origRemoveChild.apply(this, arguments as any) as T;
  };

  const origInsertBefore = Node.prototype.insertBefore;
  Node.prototype.insertBefore = function <T extends Node>(newNode: T, referenceNode: Node | null): T {
    if (referenceNode && referenceNode.parentNode !== this) {
      return newNode;
    }
    return origInsertBefore.apply(this, arguments as any) as T;
  };
}
